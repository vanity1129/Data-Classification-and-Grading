"""从各种文档格式中提取文本内容 - 支持嵌套目录结构"""
import argparse
import sys
from pathlib import Path


def extract_pdf(file_path: str) -> str:
    """从PDF文件提取文本"""
    from pypdf import PdfReader
    
    reader = PdfReader(file_path)
    text_parts = []
    
    for page in reader.pages:
        text = page.extract_text()
        if text.strip():
            text_parts.append(text)
    
    return '\n\n'.join(text_parts)


def extract_docx(file_path: str) -> str:
    """从DOCX文件提取文本"""
    from docx import Document
    
    doc = Document(file_path)
    text_parts = []
    
    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            text_parts.append(text)
    
    for table in doc.tables:
        for row in table.rows:
            row_text = ' | '.join(cell.text.strip() for cell in row.cells)
            if row_text.strip():
                text_parts.append(f"[表格] {row_text}")
    
    return '\n'.join(text_parts)


def extract_doc(file_path: str) -> str:
    """从DOC文件提取文本（尝试用docx库，可能失败）"""
    try:
        return extract_docx(file_path)
    except Exception as e:
        return f"错误：无法处理DOC格式文件，请转换为DOCX格式。原因：{str(e)}"


def extract_text(file_path: str) -> str:
    """
    提取文档文本
    
    Args:
        file_path: 文档文件路径
        
    Returns:
        提取的纯文本内容
    """
    path = Path(file_path)
    
    if not path.exists():
        raise FileNotFoundError(f"文件不存在: {file_path}")
    
    ext = path.suffix.lower()
    
    if ext == '.pdf':
        return extract_pdf(file_path)
    elif ext == '.docx':
        return extract_docx(file_path)
    elif ext == '.doc':
        return extract_doc(file_path)
    else:
        raise ValueError(f"不支持的文件格式: {ext}")


def save_text(text: str, output_file: Path):
    """
    保存提取的文本到文件
    
    Args:
        text: 文本内容
        output_file: 输出文件路径
    """
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(text)


def process_single_file(input_file: Path, output_dir: Path, flat: bool = False):
    """
    处理单个文件
    
    Args:
        input_file: 输入文件路径
        output_dir: 输出目录
        flat: 是否扁平化输出
    """
    try:
        print(f"  处理: {input_file.name}")
        
        text = extract_text(str(input_file))
        
        if flat:
            output_file = output_dir / f"{input_file.stem}.txt"
        else:
            output_file = output_dir / f"{input_file.stem}.txt"
        
        save_text(text, output_file)
        
        chars = len(text)
        print(f"    ✓ 提取 {chars} 字符 → {output_file.relative_to(output_dir.parent)}")
        
        return True
    
    except Exception as e:
        print(f"    ✗ 错误: {e}")
        return False


def process_directory(input_dir: Path, output_dir: Path, flat: bool = False):
    """
    处理目录下的所有文档文件
    
    Args:
        input_dir: 输入目录
        output_dir: 输出目录
        flat: 是否扁平化输出（不保持目录结构）
    """
    supported_exts = {'.pdf', '.docx', '.doc'}
    
    all_files = []
    for ext in supported_exts:
        all_files.extend(input_dir.rglob(f'*{ext}'))
    
    all_files = sorted(all_files)
    
    if not all_files:
        print(f"警告: 未找到任何支持的文档文件")
        return 0
    
    success_count = 0
    
    for file_path in all_files:
        try:
            print(f"  处理: {file_path.relative_to(input_dir)}")
            
            text = extract_text(str(file_path))
            
            if flat:
                output_file = output_dir / f"{file_path.stem}.txt"
            else:
                relative_path = file_path.relative_to(input_dir)
                output_file = output_dir / relative_path.parent / f"{file_path.stem}.txt"
            
            save_text(text, output_file)
            
            chars = len(text)
            print(f"    ✓ {chars} 字符")
            success_count += 1
        
        except Exception as e:
            print(f"    ✗ 错误: {e}")
    
    return success_count


def main():
    parser = argparse.ArgumentParser(
        description='从文档中提取文本 - 支持嵌套目录结构',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 处理目录（默认保持嵌套结构）
  python3 extract_text.py "测试用例/" --output "提取文本/"
  
  # 扁平化输出（所有文件到同一目录）
  python3 extract_text.py "测试用例/" --output "extracted_texts/" --flat
  
  # 处理单个文件
  python3 extract_text.py "文档.pdf" --output "output/"
"""
    )
    
    parser.add_argument(
        'input',
        help='输入文件或目录路径'
    )
    
    parser.add_argument(
        '--output',
        default='extracted_texts',
        help='输出目录路径（默认：extracted_texts）'
    )
    
    parser.add_argument(
        '--flat',
        action='store_true',
        help='扁平化输出（所有文件保存到同一目录，不保持原目录结构）'
    )
    
    args = parser.parse_args()
    
    input_path = Path(args.input)
    output_dir = Path(args.output)
    
    print("=" * 80)
    print("文档文本提取工具")
    print("=" * 80)
    print(f"输入路径: {input_path}")
    print(f"输出目录: {output_dir}")
    print(f"输出模式: {'扁平化' if args.flat else '保持嵌套结构'}")
    print("=" * 80)
    
    if input_path.is_file():
        print("\n模式: 单文件处理")
        print("-" * 80)
        success = process_single_file(input_path, output_dir, args.flat)
        total = 1
        success_count = 1 if success else 0
    
    elif input_path.is_dir():
        print("\n模式: 目录批量处理")
        print("-" * 80)
        success_count = process_directory(input_path, output_dir, args.flat)
        total = success_count
    
    else:
        print(f"错误: 路径不存在 {input_path}")
        sys.exit(1)
    
    print("\n" + "=" * 80)
    print(f"处理完成！成功: {success_count} 个文件")
    print(f"输出目录: {output_dir.absolute()}")
    print("=" * 80)


if __name__ == '__main__':
    main()
