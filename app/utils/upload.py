import os
import time
from typing import Optional

from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename


def save_uploaded_file(file: Optional[FileStorage], upload_folder: str) -> Optional[str]:
    if file is None or file.filename is None or file.filename == "":
        return None

    safe_name = secure_filename(file.filename)
    filename = f"{int(time.time() * 1000)}_{safe_name}"
    target_path = os.path.join(upload_folder, filename)
    file.save(target_path)
    return target_path
