import json
import os
import uuid
import urllib.request
from werkzeug.utils import secure_filename


def save_listing_image(file_storage, upload_folder="static/uploads"):
    """Return (image_value, is_url) where is_url is True for Cloudinary URLs."""
    if not file_storage or not file_storage.filename:
        return None, False

    file_bytes = file_storage.read()
    if not file_bytes:
        return None, False

    safe_name = secure_filename(file_storage.filename) or f"{uuid.uuid4().hex}.jpg"
    cloud_name = os.environ.get("CLOUDINARY_CLOUD_NAME", "").strip()
    upload_preset = os.environ.get("CLOUDINARY_UPLOAD_PRESET", "").strip()

    if cloud_name and upload_preset:
        boundary = f"----CampusCommerceBoundary{uuid.uuid4().hex}"
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="upload_preset"\r\n\r\n'
            f"{upload_preset}\r\n"
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{safe_name}"\r\n'
            f"Content-Type: {file_storage.mimetype or 'application/octet-stream'}\r\n\r\n"
        ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

        req = urllib.request.Request(
            f"https://api.cloudinary.com/v1_1/{cloud_name}/image/upload",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            secure_url = data.get("secure_url")
            if secure_url:
                return secure_url, True

    os.makedirs(upload_folder, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}_{safe_name}"
    with open(os.path.join(upload_folder, unique_name), "wb") as f:
        f.write(file_bytes)
    return unique_name, False
