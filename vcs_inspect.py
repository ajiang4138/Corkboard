from vcs_utils import get_blob_data


def read_blob(repo_path: str, file_hash: str):
    """
    Read a blob from the repository and print its UTF-8 text contents.

    This function retrieves the raw blob bytes using `get_blob_data()`,
    attempts to decode the result as UTF-8 text, and prints the decoded
    contents to standard output in a simple formatted block.

    This function is intended for inspection of text-based blobs. It is not
    suitable for arbitrary binary files unless additional handling is added.

    Args:
        repo_path (str):
            Path to the repository root directory containing `.corkboard`.
        file_hash (str):
            Blake2b hash identifying the blob to display.

    Returns:
        None

    Side Effects:
        - Prints blob contents or an error message to standard output.

    Notes:
        Any exception raised during blob retrieval or UTF-8 decoding is caught
        and reported as a printed error message rather than being re-raised.
    """
    
    try:
        raw_bytes = get_blob_data(repo_path, file_hash)
        text_content = raw_bytes.decode("utf-8")
        
        print("\n[File Contents:]")
        print(text_content)
        print("\n-----------------------------------")
        
    except Exception as e:
        print(f"Error reading blob: {e}")
        
if __name__ == "__main__":
    repo_path = input("Enter the path to the VCS repository: ")
    file_hash = input("Enter the Blake2b hash of the blob to read: ")
    
    read_blob(repo_path, file_hash)
                