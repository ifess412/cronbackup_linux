import os
import zipfile
import logging

def compress_file_to_zip(input_file_path):
    """Стискає файл дампа в формат .zip (використовуючи DEFLATE)"""
    output_file_path = f"{os.path.splitext(input_file_path)[0]}.zip"
    filename_inside_zip = os.path.basename(input_file_path)
    logging.info(f"Архівація файла {filename_inside_zip} у ZIP-формат...")
    
    try:
        with zipfile.ZipFile(output_file_path, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            zip_file.write(input_file_path, arcname=filename_inside_zip)
        return output_file_path
    except Exception as e:
        logging.error(f"Помилка при архівації файла в ZIP: {e}")
        if os.path.exists(output_file_path):
            os.remove(output_file_path)
        return input_file_path
