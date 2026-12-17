import io
import math

import streamlit as st
from PIL import Image, ImageDraw, ImageOps

# ---------- Constants ----------
DPI = 300
A4_MM = (210.0, 297.0)
DEFAULT_W_MM, DEFAULT_H_MM = 35.0, 45.0  # standard passport size (India/UK/EU)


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


def grid_size(w_mm, h_mm, margin_mm, gap_mm):
    usable_w = A4_MM[0] - 2 * margin_mm
    usable_h = A4_MM[1] - 2 * margin_mm
    cols = int((usable_w + gap_mm) // (w_mm + gap_mm))
    rows = int((usable_h + gap_mm) // (h_mm + gap_mm))
    return max(cols, 0), max(rows, 0)


def build_pages(photo, w_mm, h_mm, count, margin_mm, gap_mm, border, rotate):
    """Place photos from the top-left corner, row by row, on A4 pages."""
    cols, rows = grid_size(w_mm, h_mm, margin_mm, gap_mm)
    if rotate:
        # swap each photo by 90 degrees if that fits more per page
        rc, rr = grid_size(h_mm, w_mm, margin_mm, gap_mm)
        if rc * rr > cols * rows:
            photo = photo.rotate(90, expand=True)
            w_mm, h_mm, cols, rows = h_mm, w_mm, rc, rr
    per_page = cols * rows
    if per_page == 0:
        raise ValueError("Photo size is too large for an A4 page.")

    pw, ph = mm_to_px(w_mm), mm_to_px(h_mm)
    photo = photo.resize((pw, ph), Image.LANCZOS)
    page_px = (mm_to_px(A4_MM[0]), mm_to_px(A4_MM[1]))

    pages, placed = [], 0
    while placed < count:
        page = Image.new("RGB", page_px, "white")
        draw = ImageDraw.Draw(page)
        for i in range(min(per_page, count - placed)):
            r, c = divmod(i, cols)
            x = mm_to_px(margin_mm + c * (w_mm + gap_mm))
            y = mm_to_px(margin_mm + r * (h_mm + gap_mm))
            page.paste(photo, (x, y))
            if border:
                draw.rectangle([x, y, x + pw - 1, y + ph - 1], outline=(150, 150, 150), width=1)
        pages.append(page)
        placed += per_page
    return pages, per_page


def pages_to_pdf(pages):
    buf = io.BytesIO()
    pages[0].save(buf, format="PDF", resolution=DPI, save_all=True, append_images=pages[1:])
    return buf.getvalue()


# ---------- UI ----------
def main():
    st.set_page_config(page_title="Passport Photo Maker", page_icon="📷", layout="wide")
    st.title("📷 Passport Photo Maker")
    st.caption("Upload a photo, choose size and count, and download a print-ready A4 PDF.")

    uploaded = st.file_uploader("Upload photograph", type=["jpg", "jpeg", "png", "webp"])
    if not uploaded:
        st.info("Upload a photo to begin.")
        return

    side, main_col = st.columns([1, 2])

    with side:
        st.subheader("Settings")
        unit = st.radio("Unit", ["mm", "cm", "inch"], horizontal=True)
        factor = {"mm": 1.0, "cm": 10.0, "inch": 25.4}[unit]
        step = {"mm": 1.0, "cm": 0.1, "inch": 0.05}[unit]

        c1, c2 = st.columns(2)
        w = c1.number_input(f"Width ({unit})", min_value=step, value=round(DEFAULT_W_MM / factor, 2), step=step)
        h = c2.number_input(f"Height ({unit})", min_value=step, value=round(DEFAULT_H_MM / factor, 2), step=step)
        count = st.number_input("Number of photos", min_value=1, max_value=500, value=8, step=1)

        with st.expander("Layout options"):
            margin = st.number_input("Page margin (mm)", 0.0, 30.0, 5.0, 0.5)
            gap = st.number_input("Gap between photos (mm)", 0.0, 20.0, 2.0, 0.5)
            border = st.checkbox("Thin cutting border", value=True)
            rotate = st.checkbox("Rotate photos 90° if it fits more per page", value=False)

        with st.expander("Crop / position"):
            zoom = st.slider("Zoom", 1.0, 3.0, 1.0, 0.05)
            x_off = st.slider("Horizontal position", 0.0, 1.0, 0.5, 0.01)
            y_off = st.slider("Vertical position", 0.0, 1.0, 0.4, 0.01)

    w_mm, h_mm = w * factor, h * factor
    cols, rows = grid_size(w_mm, h_mm, margin, gap)

    with main_col:
        if cols * rows == 0:
            st.error("This size does not fit on an A4 page. Reduce width/height or margin.")
            return

        photo = crop_to_ratio(Image.open(uploaded), w_mm, h_mm, zoom, x_off, y_off)
        pages, per_page = build_pages(photo, w_mm, h_mm, int(count), margin, gap, border, rotate)

        st.subheader("Preview")
        st.image(pages[0], caption=f"Page 1 of {len(pages)}", use_container_width=True)
        st.success(
            f"{w_mm:.1f} × {h_mm:.1f} mm  |  {per_page} photos fit per A4 page  |  "
            f"{int(count)} photos → {len(pages)} page(s)"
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
