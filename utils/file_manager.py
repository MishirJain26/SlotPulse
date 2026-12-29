import os

# Get the main project directory
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Export folder path
EXPORT_DIR = os.path.join(BASE_DIR, "exports")


# Create exports folder if it does not exist
def create_export_folder():
    if not os.path.exists(EXPORT_DIR):
        os.makedirs(EXPORT_DIR)

    return EXPORT_DIR


# Get the complete path of an export file
def get_export_path(filename):
    create_export_folder()

    return os.path.join(EXPORT_DIR, filename)


# List all files inside exports folder
def list_export_files():
    create_export_folder()

    return os.listdir(EXPORT_DIR)


# Check whether a file exists
def file_exists(filename):
    file_path = get_export_path(filename)

    return os.path.isfile(file_path)