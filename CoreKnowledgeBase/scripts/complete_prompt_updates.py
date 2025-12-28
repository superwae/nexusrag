"""
Complete all remaining LynxAI prompt updates
"""

def update_prompt_templates():
    """Update GENERAL_PROMPT in prompt_templates.py"""
    file_path = "src/rag_knowledge_base/utils/prompt_templates.py"

    with open(file_path, 'r') as f:
        lines = f.readlines()

    # Find the line with "GENERAL_PROMPT = {"
    start_idx = None
    for i, line in enumerate(lines):
        if line.strip() == 'GENERAL_PROMPT = {':
            start_idx = i
            break

    if start_idx is None:
        print("❌ Could not find GENERAL_PROMPT")
        return False

    # Find the closing brace (end of GENERAL_PROMPT dict)
    brace_count = 0
    end_idx = None
    for i in range(start_idx, len(lines)):
        if '{' in lines[i]:
            brace_count += lines[i].count('{')
        if '}' in lines[i]:
            brace_count -= lines[i].count('}')
        if brace_count == 0 and i > start_idx:
            end_idx = i
            break

    if end_idx is None:
        print("❌ Could not find end of GENERAL_PROMPT")
        return False

    # Add import at top if not already there
    import_line = "from .lynxai_system_prompt import get_lynxai_prompt_simple\n"
    if import_line not in lines:
        # Find where to insert (after existing imports)
        insert_idx = 0
        for i, line in enumerate(lines):
            if line.startswith('from') or line.startswith('import'):
                insert_idx = i + 1
        lines.insert(insert_idx, import_line)
        # Adjust indices after insertion
        start_idx += 1
        end_idx += 1

    # Replace GENERAL_PROMPT
    new_general_prompt = '''GENERAL_PROMPT = {
    "system": get_lynxai_prompt_simple(),
    "temperature": 0.3,
    "max_tokens": 16000
}
'''

    # Replace the lines
    new_lines = lines[:start_idx] + [new_general_prompt] + lines[end_idx+1:]

    with open(file_path, 'w') as f:
        f.writelines(new_lines)

    print(f"✅ Updated {file_path}")
    return True


def update_optimized_reasoning_agent():
    """Update inline prompts in optimized_reasoning_agent_service.py"""
    file_path = "src/rag_knowledge_base/services/optimized_reasoning_agent_service.py"

    with open(file_path, 'r') as f:
        content = f.read()

    # Add import if not there
    if 'from ..utils.lynxai_system_prompt import get_lynxai_prompt_simple' not in content:
        # Find the imports section
        import_section_end = content.find('\n\nclass')
        if import_section_end > 0:
            import_line = 'from ..utils.lynxai_system_prompt import get_lynxai_prompt_simple\n'
            content = content[:import_section_end] + '\n' + import_line + content[import_section_end:]

    # Replace inline system prompts with function call
    import re

    # Pattern to match system_prompt="""...""" (multi-line)
    pattern = r'system_prompt="""You are LynxAI.*?""",'

    # Count matches
    matches = re.findall(pattern, content, re.DOTALL)
    print(f"Found {len(matches)} inline system prompts to replace")

    # Replace all matches
    content = re.sub(pattern, 'system_prompt=get_lynxai_prompt_simple(),', content, flags=re.DOTALL)

    with open(file_path, 'w') as f:
        f.write(content)

    print(f"✅ Updated {file_path}")
    return True


if __name__ == "__main__":
    print("🔄 Updating remaining LynxAI prompts...")
    print()

    success1 = update_prompt_templates()
    print()

    success2 = update_optimized_reasoning_agent()
    print()

    if success1 and success2:
        print("✅ All prompt updates completed successfully!")
    else:
        print("⚠️  Some updates failed. Please check the output above.")
