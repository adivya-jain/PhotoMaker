import io

import streamlit as st
from PIL import Image, ImageDraw, ImageOps

# ---------- Constants ----------
DPI = 300
A4_MM = (210.0, 297.0)
DEFAULT_W_MM, DEFAULT_H_MM = 35.0, 45.0  # standard passport size (India/UK/EU)

# border name -> thickness in mm (drawn inside the photo edge, so size stays exact)
BORDERS = {
    "None": 0.0,
    "Thin": 0.2,
    "Little thick": 0.5,
    "Thick": 1.0,
}


# background name -> RGB colour (common passport / visa backgrounds)
BACKGROUNDS = {
    "White": (255, 255, 255),
    "Light blue": (191, 217, 242),
    "Light grey": (230, 230, 230),
}

# background-removal models (downloaded automatically on first use)
BG_MODELS = {
    "Fast (silueta, lighter)": "silueta",
    "Best for people (u2net_human_seg, heavier)": "u2net_human_seg",
}


def mm_to_px(mm: float) -> int:
    return round(mm / 25.4 * DPI)


# ---------- Core logic ----------
def crop_to_ratio(img, w_mm, h_mm, zoom=1.0, x_off=0.5, y_off=0.4):
    """Crop the image to the target aspect ratio.
    zoom >= 1 zooms in; x_off / y_off (0..1) move the crop window."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    target = w_mm / h_mm
    iw, ih = img.size
    if iw / ih > target:           # image too wide
        ch, cw = ih, ih * target
    else:                          # image too tall
        cw, ch = iw, iw / target
    cw, ch = cw / zoom, ch / zoom
    left = (iw - cw) * x_off
    top = (ih - ch) * y_off
    return img.crop((round(left), round(top), round(left + cw), round(top + ch)))


@st.cache_resource(show_spinner=False)
def get_session(model: str):
    from rembg import new_session
    return new_session(model)


@st.cache_data(show_spinner=False, max_entries=30)
def remove_background_png(data: bytes, model: str) -> bytes:
    """Remove background; returns a transparent PNG. Cached so it runs once per photo."""
    from rembg import remove
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    img.thumbnail((2000, 2000))  # only shrinks; keeps it fast
    out = remove(img, session=get_session(model))
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


def composite_on_bg(cutout, rgb):
    """Paste a transparent cut-out on a solid colour background."""
    cutout = cutout.convert("RGBA")
    bg = Image.new("RGBA", cutout.size, rgb + (255,))
    return Image.alpha_composite(bg, cutout).convert("RGB")


def grid_size(w_mm, h_mm, margin_mm, gap_mm):
    usable_w = A4_MM[0] - 2 * margin_mm
    usable_h = A4_MM[1] - 2 * margin_mm
    cols = int((usable_w + gap_mm) // (w_mm + gap_mm))
    rows = int((usable_h + gap_mm) // (h_mm + gap_mm))
    return max(cols, 0), max(rows, 0)


def build_pages(items, w_mm, h_mm, margin_mm, gap_mm, border_mm, rotate):
    """items: list of (cropped PIL photo, count).
    All photos are placed one after another from the top-left corner,
    row by row, so no space is wasted between different people."""
    cols, rows = grid_size(w_mm, h_mm, margin_mm, gap_mm)
    do_rotate = False
    if rotate:
        rc, rr = grid_size(h_mm, w_mm, margin_mm, gap_mm)
        if rc * rr > cols * rows:
            do_rotate = True
            w_mm, h_mm, cols, rows = h_mm, w_mm, rc, rr
    per_page = cols * rows
    if per_page == 0:
        raise ValueError("Photo size is too large for an A4 page.")

    pw, ph = mm_to_px(w_mm), mm_to_px(h_mm)
    bw = mm_to_px(border_mm) if border_mm > 0 else 0

    sequence = []
    for photo, n in items:
        if do_rotate:
            photo = photo.rotate(90, expand=True)
        photo = photo.resize((pw, ph), Image.LANCZOS)
        if bw:
            ImageDraw.Draw(photo).rectangle(
                [0, 0, pw - 1, ph - 1], outline=(90, 90, 90), width=max(bw, 1)
            )
        sequence.extend([photo] * n)

    page_px = (mm_to_px(A4_MM[0]), mm_to_px(A4_MM[1]))
    pages = []
    for start in range(0, len(sequence), per_page):
        page = Image.new("RGB", page_px, "white")
        for i, photo in enumerate(sequence[start:start + per_page]):
            r, c = divmod(i, cols)
            x = mm_to_px(margin_mm + c * (w_mm + gap_mm))
            y = mm_to_px(margin_mm + r * (h_mm + gap_mm))
            page.paste(photo, (x, y))
        pages.append(page)
    return pages, per_page, len(sequence)


def pages_to_pdf(pages):
    buf = io.BytesIO()
    pages[0].save(buf, format="PDF", resolution=DPI, save_all=True, append_images=pages[1:])
    return buf.getvalue()


# ---------- UI ----------
def main():
    st.set_page_config(page_title="Passport Photo Maker", page_icon="📷", layout="wide")
    st.title("📷 Passport Photo Maker")
    st.caption("Upload one or more photos, set size and count for each, and download a print-ready A4 PDF.")

    uploaded = st.file_uploader(
        "Upload photographs (you can select multiple)",
        type=["jpg", "jpeg", "png", "webp"],
        accept_multiple_files=True,
    )
    if not uploaded:
        st.info("Upload at least one photo to begin.")
        return

    side, main_col = st.columns([1, 2])

    with side:
        st.subheader("Size & layout")
        unit = st.radio("Unit", ["mm", "cm", "inch"], horizontal=True)
        factor = {"mm": 1.0, "cm": 10.0, "inch": 25.4}[unit]
        step = {"mm": 1.0, "cm": 0.1, "inch": 0.05}[unit]

        c1, c2 = st.columns(2)
        w = c1.number_input(f"Width ({unit})", min_value=step, value=round(DEFAULT_W_MM / factor, 2), step=step)
        h = c2.number_input(f"Height ({unit})", min_value=step, value=round(DEFAULT_H_MM / factor, 2), step=step)

        border_name = st.selectbox("Border", list(BORDERS.keys()), index=1)

        with st.expander("More layout options"):
            margin = st.number_input("Page margin (mm)", 0.0, 30.0, 5.0, 0.5)
            gap = st.number_input("Gap between photos (mm)", 0.0, 20.0, 2.0, 0.5)
            rotate = st.checkbox("Rotate photos 90° if it fits more per page", value=False)
            bg_model_name = st.selectbox("Background removal model", list(BG_MODELS.keys()), index=0)

    w_mm, h_mm = w * factor, h * factor
    cols, rows = grid_size(w_mm, h_mm, margin, gap)

    with main_col:
        if cols * rows == 0:
            st.error("This size does not fit on an A4 page. Reduce width/height or margin.")
            return

        st.subheader("Your photos")
        items = []
        for idx, f in enumerate(uploaded):
            key = f"{idx}_{f.name}_{f.size}"
            with st.container(border=True):
                t, s = st.columns([1, 2])
                original = ImageOps.exif_transpose(Image.open(f)).convert("RGB")
                count = s.number_input("Number of copies", 0, 500, 4, 1, key=f"n_{key}")
                remove_bg = s.checkbox("Remove background", key=f"rb_{key}")
                if remove_bg:
                    bg_name = s.radio("Background colour", list(BACKGROUNDS.keys()), horizontal=True, key=f"bg_{key}")
                    try:
                        with st.spinner("Removing background..."):
                            png = remove_background_png(f.getvalue(), BG_MODELS[bg_model_name])
                        original = composite_on_bg(Image.open(io.BytesIO(png)), BACKGROUNDS[bg_name])
                    except ImportError:
                        s.error("Background removal needs the 'rembg' and 'onnxruntime' packages (see requirements.txt).")
                    except Exception as e:
                        s.error(f"Background removal failed: {e}")
                t.image(original, caption=f.name, use_container_width=True)
                with s.expander("Crop / position"):
                    zoom = st.slider("Zoom", 1.0, 3.0, 1.0, 0.05, key=f"z_{key}")
                    x_off = st.slider("Horizontal position", 0.0, 1.0, 0.5, 0.01, key=f"x_{key}")
                    y_off = st.slider("Vertical position", 0.0, 1.0, 0.4, 0.01, key=f"y_{key}")
                if count > 0:
                    items.append((crop_to_ratio(original, w_mm, h_mm, zoom, x_off, y_off), int(count)))

        if not items:
            st.warning("Set at least one photo's copies above 0.")
            return

        pages, per_page, total = build_pages(items, w_mm, h_mm, margin, gap, BORDERS[border_name], rotate)

        st.subheader("Preview")
        page_no = 1
        if len(pages) > 1:
            page_no = st.number_input("Preview page", 1, len(pages), 1, 1)
        st.image(pages[page_no - 1], caption=f"Page {page_no} of {len(pages)}", use_container_width=True)
        st.success(
            f"{w_mm:.1f} × {h_mm:.1f} mm  |  {per_page} photos fit per A4 page  |  "
            f"{total} photos → {len(pages)} page(s)"
        )
        st.download_button(
            "⬇️ Download A4 PDF",
            data=pages_to_pdf(pages),
            file_name="passport_photos_A4.pdf",
            mime="application/pdf",
            type="primary",
        )
        st.caption("Print at 100% / 'Actual size' (not 'Fit to page') so photos keep their exact size.")


if __name__ == "__main__":
    main()
