#!/usr/bin/env python3
"""
Clean RTF formatting codes from text files in the data folder
"""
import os
import re
from striprtf.striprtf import rtf_to_text


def clean_rtf_text(text: str) -> str:
    """
    Clean RTF formatting from a text string

    Args:
        text: Input text that may contain RTF formatting

    Returns:
        Cleaned plain text
    """
    if not text:
        return text

    # Check if it's RTF format
    if text.strip().startswith('{\\rtf'):
        try:
            # Use striprtf library to convert RTF to plain text
            cleaned_text = rtf_to_text(text)

            # Additional cleanup
            cleaned_text = re.sub(r'\n{3,}', '\n\n', cleaned_text)  # Remove excessive newlines
            cleaned_text = cleaned_text.strip()

            return cleaned_text
        except Exception as e:
            print(f"  ⚠️  Warning: Error cleaning RTF text: {e}")
            # Return original text if cleaning fails
            return text

    # Not RTF, return as-is
    return text


def clean_rtf_file(file_path):
    """Clean RTF formatting from a single file"""
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()

        # Check if it's RTF format
        if content.startswith('{\\rtf'):
            print(f"  Cleaning RTF file: {os.path.basename(file_path)}")
            # Use striprtf library to convert RTF to plain text
            cleaned_content = rtf_to_text(content)

            # Additional cleanup
            cleaned_content = re.sub(r'\n{3,}', '\n\n', cleaned_content)  # Remove excessive newlines
            cleaned_content = cleaned_content.strip()

            # Write cleaned content back
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(cleaned_content)

            print(f"  ✓ Cleaned: {os.path.basename(file_path)}")
            return True
        else:
            print(f"  ○ Not RTF, skipping: {os.path.basename(file_path)}")
            return False

    except Exception as e:
        print(f"  ✗ Error cleaning {file_path}: {e}")
        return False

def clean_data_folder(folder_path='data'):
    """Clean all RTF files in the data folder"""
    print(f"\n{'='*60}")
    print("Cleaning RTF files in data folder")
    print('='*60)

    cleaned_count = 0
    skipped_count = 0

    for filename in os.listdir(folder_path):
        if filename.endswith('.txt'):
            file_path = os.path.join(folder_path, filename)
            if clean_rtf_file(file_path):
                cleaned_count += 1
            else:
                skipped_count += 1

    print(f"\n{'='*60}")
    print(f"✓ Cleaned: {cleaned_count} files")
    print(f"○ Skipped: {skipped_count} files")
    print('='*60)

if __name__ == '__main__':
    clean_data_folder()
