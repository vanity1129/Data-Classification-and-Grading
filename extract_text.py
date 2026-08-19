"""从各种文档格式中提取文本内容 - 支持嵌套目录结构"""
import argparse
import csv
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


SUPPORTED_EXTENSIONS = {
    '.txt', '.md', '.csv', '.pdf', '.doc', '.docx', '.ppt', '.pptx',
    '.xls', '.xlsx', '.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff'
}


def extract_plain_text(file_path: str) -> str:
    path = Path(file_path)
    for encoding in ('utf-8', 'utf-8-sig', 'gb18030'):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f'无法识别文本编码: {file_path}')


def extract_csv(file_path: str) -> str:
    raw = extract_plain_text(file_path)
    rows = csv.reader(raw.splitlines())
    return '\n'.join(' | '.join(cell.strip() for cell in row) for row in rows)


def extract_image_ocr(file_path: str) -> str:
    """图片OCR。需要Pillow、pytesseract及系统tesseract程序。"""
    try:
        from PIL import Image
        import pytesseract
    except ImportError as exc:
        raise RuntimeError('图片OCR需要安装 Pillow 和 pytesseract') from exc
    text = pytesseract.image_to_string(Image.open(file_path), lang='chi_sim+eng')
    if not text.strip():
        raise ValueError('OCR未提取到有效文本')
    return text.strip()


def extract_pdf(file_path: str) -> str:
    """从PDF文件提取文本"""
    from pypdf import PdfReader
    
    reader = PdfReader(file_path)
    text_parts = []
    
    for page_number, page in enumerate(reader.pages, 1):
        text = page.extract_text()
        if text.strip():
            text_parts.append(f'【第{page_number}页】\n{text}')

    # 文本型PDF直接返回；扫描PDF在可用时使用PyMuPDF+pytesseract回退。
    extracted = '\n\n'.join(text_parts)
    if len(extracted.strip()) >= 30:
        return extracted
    try:
        import fitz
        from PIL import Image
        import pytesseract
        import io
        ocr_parts = []
        with fitz.open(file_path) as pdf:
            for page_number, page in enumerate(pdf, 1):
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                image = Image.open(io.BytesIO(pix.tobytes('png')))
                page_text = pytesseract.image_to_string(image, lang='chi_sim+eng').strip()
                if page_text:
                    ocr_parts.append(f'【第{page_number}页 OCR】\n{page_text}')
        if ocr_parts:
            return '\n\n'.join(ocr_parts)
    except (ImportError, RuntimeError):
        pass

    if not extracted.strip():
        raise ValueError('PDF没有可提取文本；扫描PDF需要PyMuPDF、Pillow、pytesseract和tesseract-ocr')
    return extracted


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
    """通过LibreOffice将旧DOC转换成DOCX后提取。"""
    return extract_legacy_office(file_path, '.docx', extract_docx)


def extract_pptx(file_path: str) -> str:
    try:
        from pptx import Presentation
    except ImportError as exc:
        raise RuntimeError('PPTX提取需要安装 python-pptx') from exc
    presentation = Presentation(file_path)
    parts = []
    for index, slide in enumerate(presentation.slides, 1):
        slide_parts = [f'【第{index}页幻灯片】']
        for shape in slide.shapes:
            if getattr(shape, 'has_text_frame', False) and shape.text.strip():
                slide_parts.append(shape.text.strip())
            if getattr(shape, 'has_table', False):
                for row in shape.table.rows:
                    slide_parts.append('[表格] ' + ' | '.join(cell.text.strip() for cell in row.cells))
        if len(slide_parts) > 1:
            parts.append('\n'.join(slide_parts))
    return '\n\n'.join(parts)


def extract_ppt_binary(file_path: str) -> str:
    """直接读取旧版PowerPoint二进制文本记录，作为LibreOffice不可用时的回退。"""
    try:
        import olefile
    except ImportError as exc:
        raise RuntimeError('旧版PPT回退解析需要安装 olefile') from exc
    ole = olefile.OleFileIO(file_path)
    if not ole.exists('PowerPoint Document'):
        ole.close()
        raise ValueError('旧版PPT缺少PowerPoint Document数据流')
    data = ole.openstream('PowerPoint Document').read()
    ole.close()
    text_parts = []

    def walk_records(buffer: bytes, depth: int = 0):
        position = 0
        while position + 8 <= len(buffer):
            version_instance, record_type, record_length = struct.unpack_from('<HHI', buffer, position)
            position += 8
            if record_length > len(buffer) - position:
                break
            payload = buffer[position:position + record_length]
            position += record_length
            record_version = version_instance & 0xF
            if record_type == 4000:  # TextCharsAtom, UTF-16LE
                value = payload.decode('utf-16le', errors='ignore').replace('\x00', '').strip()
                if value:
                    text_parts.append(value)
            elif record_type == 4008:  # TextBytesAtom
                value = payload.decode('gb18030', errors='ignore').replace('\x00', '').strip()
                if value:
                    text_parts.append(value)
            elif record_version == 0xF and depth < 30:
                walk_records(payload, depth + 1)

    walk_records(data)
    cleaned = []
    ignored = {'*', '单击此处编辑母版标题样式', '单击此处编辑母版副标题样式'}
    for value in text_parts:
        if value in ignored or value.startswith('单击此处编辑母版文本样式'):
            continue
        cleaned.append(value.replace('\r', '\n'))
    result = '\n\n'.join(cleaned)
    if len(result.strip()) < 30:
        raise ValueError('旧版PPT未提取到足够文本')
    return result


def extract_ppt(file_path: str) -> str:
    try:
        return extract_legacy_office(file_path, '.pptx', extract_pptx)
    except RuntimeError:
        return extract_ppt_binary(file_path)


def extract_xlsx(file_path: str) -> str:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError('XLSX提取需要安装 openpyxl') from exc
    workbook = load_workbook(file_path, read_only=True, data_only=True)
    parts = []
    for sheet in workbook.worksheets:
        rows = []
        for row in sheet.iter_rows(values_only=True):
            values = ['' if value is None else str(value).strip() for value in row]
            while values and not values[-1]:
                values.pop()
            if any(values):
                rows.append(' | '.join(values))
        if rows:
            parts.append(f'【工作表：{sheet.title}】\n' + '\n'.join(rows))
    workbook.close()
    return '\n\n'.join(parts)


def extract_legacy_office(file_path: str, target_ext: str, extractor) -> str:
    """使用LibreOffice转换DOC/PPT/XLS旧格式；转换只发生在临时目录。"""
    with tempfile.TemporaryDirectory(prefix='data_security_convert_') as temp_dir:
        try:
            subprocess.run(
                ['libreoffice', '--headless', '--convert-to', target_ext.lstrip('.'),
                 '--outdir', temp_dir, file_path],
                check=True, capture_output=True, text=True, timeout=120
            )
        except OSError as exc:
            raise RuntimeError(f'{Path(file_path).suffix}格式需要安装LibreOffice') from exc
        converted = Path(temp_dir) / f'{Path(file_path).stem}{target_ext}'
        if not converted.exists():
            raise RuntimeError(f'LibreOffice转换失败: {file_path}')
        return extractor(str(converted))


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
    
    if ext in {'.txt', '.md'}:
        return extract_plain_text(file_path)
    elif ext == '.csv':
        return extract_csv(file_path)
    elif ext == '.pdf':
        return extract_pdf(file_path)
    elif ext == '.docx':
        return extract_docx(file_path)
    elif ext == '.doc':
        return extract_doc(file_path)
    elif ext == '.pptx':
        return extract_pptx(file_path)
    elif ext == '.ppt':
        return extract_ppt(file_path)
    elif ext == '.xlsx':
        return extract_xlsx(file_path)
    elif ext == '.xls':
        return extract_legacy_office(file_path, '.xlsx', extract_xlsx)
    elif ext in {'.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff'}:
        return extract_image_ocr(file_path)
    else:
        raise ValueError(f"不支持的文件格式: {ext}")


def extract_document(file_path: str) -> dict:
    """返回文本及可追踪的结构化抽取元数据。"""
    path = Path(file_path)
    text = extract_text(file_path)
    ext = path.suffix.lower()
    methods = {
        '.pdf': 'pypdf_or_ocr', '.docx': 'python-docx', '.doc': 'libreoffice+python-docx',
        '.pptx': 'python-pptx', '.ppt': 'libreoffice+python-pptx',
        '.xlsx': 'openpyxl', '.xls': 'libreoffice+openpyxl',
        '.png': 'tesseract-ocr', '.jpg': 'tesseract-ocr', '.jpeg': 'tesseract-ocr',
        '.bmp': 'tesseract-ocr', '.tif': 'tesseract-ocr', '.tiff': 'tesseract-ocr',
        '.csv': 'csv', '.txt': 'plain-text', '.md': 'plain-text'
    }
    section_pattern = r'^【(?:第\d+页(?: OCR)?|第\d+页幻灯片|工作表：[^】]+)】$'
    sections = [line for line in text.splitlines() if re.match(section_pattern, line.strip())]
    warnings = []
    if len(text.strip()) < 30:
        warnings.append('提取文本过短，分类可靠性可能较低')
    return {
        'source_file': str(path),
        'file_name': path.name,
        'file_type': ext.lstrip('.'),
        'extraction_method': methods.get(ext, 'unknown'),
        'full_text': text,
        'sections': sections,
        'warnings': warnings,
        'quality': {
            'char_count': len(text),
            'section_count': len(sections),
            'ocr_used': ' OCR】' in text or ext in {'.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff'},
            'empty': not bool(text.strip())
        }
    }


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


def save_metadata(document: dict, output_file: Path):
    metadata = {key: value for key, value in document.items() if key != 'full_text'}
    metadata_file = output_file.with_suffix('.meta.json')
    with open(metadata_file, 'w', encoding='utf-8') as file:
        json.dump(metadata, file, ensure_ascii=False, indent=2)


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
        
        document = extract_document(str(input_file))
        text = document['full_text']
        
        if flat:
            output_file = output_dir / f"{input_file.stem}.txt"
        else:
            output_file = output_dir / f"{input_file.stem}.txt"
        
        save_text(text, output_file)
        save_metadata(document, output_file)
        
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
    supported_exts = SUPPORTED_EXTENSIONS
    
    all_files = sorted(
        path for path in input_dir.rglob('*')
        if path.is_file() and path.suffix.lower() in supported_exts
    )
    
    if not all_files:
        print(f"警告: 未找到任何支持的文档文件")
        return 0
    
    success_count = 0
    
    for file_path in all_files:
        try:
            print(f"  处理: {file_path.relative_to(input_dir)}")
            
            document = extract_document(str(file_path))
            text = document['full_text']
            
            if flat:
                output_file = output_dir / f"{file_path.stem}.txt"
            else:
                relative_path = file_path.relative_to(input_dir)
                output_file = output_dir / relative_path.parent / f"{file_path.stem}.txt"
            
            save_text(text, output_file)
            save_metadata(document, output_file)
            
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
        total = sum(
            1 for path in input_path.rglob('*')
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
        )
    
    else:
        print(f"错误: 路径不存在 {input_path}")
        sys.exit(1)
    
    print("\n" + "=" * 80)
    print(f"处理完成！成功: {success_count}/{total} 个文件")
    print(f"输出目录: {output_dir.absolute()}")
    print("=" * 80)


if __name__ == '__main__':
    main()
