# Passport Photo Maker

Upload a photo -> choose size and count -> download an A4 PDF with photos packed from the top-left corner.

## Run locally
    pip install -r requirements.txt
    streamlit run app.py

## Deploy free on Streamlit Community Cloud
1. Create a GitHub repo and upload `app.py` and `requirements.txt`.
2. Go to https://share.streamlit.io and sign in with GitHub.
3. Click "Create app", pick your repo, branch `main`, main file `app.py`, then Deploy.
4. You get a public URL like `https://yourshop.streamlit.app`.

## Deploy with Docker (Render, Railway, any VPS)
    docker build -t passport-app .
    docker run -p 8501:8501 passport-app
On Render: New > Web Service > connect repo > Runtime: Docker.
