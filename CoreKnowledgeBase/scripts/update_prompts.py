"""
Script to update YOUMNA prompts in service files
"""
import re

def update_unified_gpt5_service():
    """Update the _build_youmna_system_prompt_with_tools method"""
    file_path = "src/rag_knowledge_base/services/unified_gpt5_service.py"

    with open(file_path, 'r') as f:
        content = f.read()

    # Find and replace the method
    # Pattern: from method definition to the closing triple quotes and newline before next method
    pattern = r'(    def _build_youmna_system_prompt_with_tools\(self\) -> str:\s*"""[^"]*"""\s*return """)(.*?)("""\s*\n\s*def )'

    replacement = r'\1' + 'REPLACED_BY_IMPORT' + r'\3'

    # First, let's just replace the return statement
    new_method = '''    def _build_youmna_system_prompt_with_tools(self) -> str:
        """
        Build YOUMNA system prompt for function calling approach
        """
        return get_youmna_prompt_with_tools()'''

    # Find the method start
    method_start = content.find('    def _build_youmna_system_prompt_with_tools(self) -> str:')
    if method_start == -1:
        print("Method not found!")
        return False

    # Find the next method definition after this one
    next_method = content.find('\n    def ', method_start + 10)
    if next_method == -1:
        print("Next method not found!")
        return False

    # Replace the method
    new_content = content[:method_start] + new_method + '\n\n' + content[next_method:]

    with open(file_path, 'w') as f:
        f.write(new_content)

    print(f"✅ Updated {file_path}")
    return True

if __name__ == "__main__":
    update_unified_gpt5_service()
