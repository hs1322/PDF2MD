import os
import fitz  # PyMuPDF
from flask import Flask, request, render_template, send_file, jsonify
from werkzeug.utils import secure_filename
import re

# OCR은 선택적 임포트
try:
    import pytesseract
    from pdf2image import convert_from_path
    from PIL import Image
    OCR_AVAILABLE = True
    
    # Windows에서 Tesseract 경로 설정 (필요시 수정)
    if os.name == 'nt':  # Windows
        tesseract_path = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
        if os.path.exists(tesseract_path):
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
        
except ImportError:
    OCR_AVAILABLE = False
    print("OCR 기능이 비활성화되었습니다. (pytesseract 또는 pdf2image 설치 필요)")

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# OCR/Poppler 설정 (필요 시 수정)
POPPLER_PATH = r"C:\\poppler-25.07.0-0\\Library\\bin"
FORCE_OCR_DEFAULT = False  # 항상 OCR 강제시 True
OCR_DPI = 400  # OCR 렌더링 DPI
OCR_OEM = 1    # 1=LSTM only
OCR_PSM_PRIMARY = 6

# 업로드 폴더 생성
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'pdf'}


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def extract_text_from_pdf(pdf_path):
    """PDF에서 텍스트를 추출합니다."""
    text_content = []
    doc = fitz.open(pdf_path)
    
    for page_num in range(len(doc)):
        page = doc[page_num]
        blocks = page.get_text("dict")
        
        for block in blocks["blocks"]:
            if "lines" in block:
                for line in block["lines"]:
                    for span in line["spans"]:
                        text = span["text"]
                        if text.strip():
                            text_content.append({
                                'text': text,
                                'bbox': span["bbox"],
                                'size': span["size"],
                                'flags': span["flags"]
                            })
    
    doc.close()
    return text_content


def analyze_page_for_ocr(page):
    """한 페이지의 텍스트 길이와 이미지 포함 여부를 분석합니다."""
    info = {"text_len": 0, "has_image": False}
    blocks = page.get_text("dict").get("blocks", [])
    for block in blocks:
        if block.get("type") == 1:
            info["has_image"] = True
        elif "lines" in block:
            for line in block["lines"]:
                for span in line.get("spans", []):
                    t = span.get("text", "")
                    if t:
                        info["text_len"] += len(t)
    return info


def _preprocess_pil_for_ocr(img: 'Image.Image') -> 'Image.Image':
    from PIL import ImageOps, ImageFilter
    gray = img.convert('L')
    auto = ImageOps.autocontrast(gray)
    denoised = auto.filter(ImageFilter.MedianFilter(size=3))
    bw = denoised.point(lambda x: 255 if x > 170 else 0, mode='1')
    up = bw.resize((bw.width * 2, bw.height * 2), Image.LANCZOS)
    return up.convert('L')


def ocr_page_with_pymupdf(page, dpi: int = OCR_DPI) -> str:
    """PyMuPDF 렌더링을 사용해 페이지 단위 OCR 수행."""
    try:
        if not OCR_AVAILABLE:
            return ""
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        mode = "RGB" if pix.n < 4 else "RGBA"
        img = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
        proc = _preprocess_pil_for_ocr(img)
        cfg_primary = f"--oem {OCR_OEM} --psm {OCR_PSM_PRIMARY}"
        text = pytesseract.image_to_string(proc, lang="kor+eng", config=cfg_primary)
        if len(text.strip()) < 15:
            for psm in (4, 3, 11):
                cfg = f"--oem {OCR_OEM} --psm {psm}"
                text = pytesseract.image_to_string(proc, lang="kor+eng", config=cfg)
                if len(text.strip()) >= 15:
                    break
        return text
    except Exception as e:
        print(f"페이지 OCR 오류: {e}")
        return ""

def _ocr_image_block_from_bbox(page, bbox: list, dpi: int = OCR_DPI) -> str:
    """지정된 bbox 영역만 잘라 OCR 수행."""
    try:
        rect = fitz.Rect(bbox)
        pix = page.get_pixmap(dpi=dpi, alpha=False, clip=rect)
        mode = "RGB" if pix.n < 4 else "RGBA"
        img = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
        proc = _preprocess_pil_for_ocr(img)
        cfg = f"--oem {OCR_OEM} --psm {OCR_PSM_PRIMARY}"
        text = pytesseract.image_to_string(proc, lang="kor+eng", config=cfg) if OCR_AVAILABLE else ""
        return text.strip()
    except Exception as e:
        print(f"블록 OCR 오류: {e}")
        return ""

def extract_page_text_block_hybrid(page, force_ocr: bool) -> str:
    """블록 단위 하이브리드 추출: 텍스트 블록은 텍스트, 이미지 블록은 OCR."""
    blocks = page.get_text("dict").get("blocks", [])
    pieces = []
    for block in sorted(blocks, key=lambda b: (b.get("bbox", [0,0,0,0])[1], b.get("bbox", [0,0,0,0])[0])):
        btype = block.get("type", 0)
        if btype == 0 and not force_ocr:
            # 텍스트 블록
            line_texts = []
            for line in block.get("lines", []):
                spans_text = " ".join(span.get("text", "").strip() for span in line.get("spans", []) if span.get("text"))
                if spans_text.strip():
                    line_texts.append(spans_text.strip())
            if line_texts:
                pieces.append("\n".join(line_texts))
        else:
            # 이미지 블록 또는 강제 OCR인 경우
            text = _ocr_image_block_from_bbox(page, block.get("bbox")) if OCR_AVAILABLE else ""
            if text:
                pieces.append(text)
    return "\n".join(pieces).strip()

def extract_text_with_ocr(pdf_path):
    """OCR을 사용하여 PDF에서 텍스트를 추출합니다."""
    text_content = []
    
    try:
        # PDF -> Image 변환 (고해상도, Poppler 경로 지정)
        convert_kwargs = {"dpi": 300}
        if os.name == 'nt' and os.path.exists(POPPLER_PATH):
            convert_kwargs["poppler_path"] = POPPLER_PATH
        images = convert_from_path(pdf_path, **convert_kwargs)
        
        for page_num, image in enumerate(images):
            # OCR 수행 (한글+영어, 일반 페이지 레이아웃)
            text = pytesseract.image_to_string(image, lang='kor+eng', config='--psm 6')
            text_content.append(f"--- 페이지 {page_num + 1} ---\n{text}\n")
    
    except Exception as e:
        print(f"OCR 오류: {e}")
    
    return '\n'.join(text_content)


def needs_ocr(text_content):
    """텍스트가 거의 없으면 OCR이 필요한지 확인합니다."""
    total_chars = sum(len(item['text']) for item in text_content)
    return total_chars < 100  # 텍스트가 100자 미만이면 OCR 필요


def format_text_to_markdown(text_content):
    """추출된 텍스트를 Markdown 형식으로 변환합니다."""
    if not text_content:
        return ""
    
    lines = []
    current_line = []
    
    # 폰트 크기 기준으로 정렬
    sorted_content = sorted(text_content, key=lambda x: (x['bbox'][1], x['bbox'][0]))
    
    prev_y = None
    prev_size = None
    current_paragraph = []
    
    for item in sorted_content:
        text = item['text']
        size = item['size']
        y = item['bbox'][1]
        
        # 새로운 줄로 간주 (y 좌표 차이가 크면)
        if prev_y is not None and abs(y - prev_y) > 5:
            if current_paragraph:
                lines.append(' '.join(current_paragraph))
            current_paragraph = [text]
        else:
            # 같은 줄이면 공백 추가
            if current_paragraph:
                current_paragraph.append(text)
            else:
                current_paragraph.append(text)
        
        prev_y = y
        prev_size = size
    
    # 마지막 문단 추가
    if current_paragraph:
        lines.append(' '.join(current_paragraph))
    
    return '\n\n'.join(lines)


def process_pdf_to_markdown(pdf_path, force_ocr: bool = False):
    """PDF를 Markdown으로 변환 (블록 단위 하이브리드 + 페이지 폴백)"""
    result_lines = []
    with fitz.open(pdf_path) as doc:
        for page_index in range(len(doc)):
            page = doc[page_index]
            # 1) 블록 단위 하이브리드
            page_text = extract_page_text_block_hybrid(page, force_ocr=force_ocr)
            # 2) 결과가 너무 약하면 페이지 단위 전략으로 폴백
            if len(page_text.strip()) < 10:
                analysis = analyze_page_for_ocr(page)
                use_ocr = force_ocr or (analysis.get("text_len",0) < 50 and analysis.get("has_image",False))
                if use_ocr and OCR_AVAILABLE:
                    page_text = ocr_page_with_pymupdf(page, dpi=OCR_DPI)
                if not page_text.strip():
                    page_text = page.get_text("text")

            result_lines.append(f"--- 페이지 {page_index+1} ---\n{page_text.strip()}\n")

    markdown_text = "\n".join(result_lines)
    markdown_text = detect_headers(markdown_text)
    return markdown_text


def detect_headers(text):
    """큰 텍스트를 헤더로 변환"""
    lines = text.split('\n')
    result = []
    
    for line in lines:
        stripped = line.strip()
        if not stripped:
            result.append('')
            continue
        
        # 대문자로 시작하고 짧은 줄은 헤더로 간주
        if (stripped[0].isupper() and len(stripped) < 60 and 
            not stripped.endswith('.') and not stripped.endswith(',') and
            ' ' not in stripped.replace(' ', '')):
            result.append(f"## {stripped}")
        else:
            result.append(stripped)
    
    return '\n'.join(result)


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/favicon.ico')
def favicon():
    return ('', 204)


@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': '파일이 업로드되지 않았습니다.'}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({'error': '파일이 선택되지 않았습니다.'}), 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        input_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(input_path)
        
        try:
            # PDF를 Markdown으로 변환 (요청별 OCR 강제 반영)
            force_ocr_param = request.form.get('force_ocr', 'false').lower() == 'true'
            force_ocr_flag = force_ocr_param or FORCE_OCR_DEFAULT
            markdown_text = process_pdf_to_markdown(input_path, force_ocr=force_ocr_flag)
            
            # Markdown 파일 저장
            output_filename = filename.rsplit('.', 1)[0] + '.md'
            output_path = os.path.join(app.config['UPLOAD_FOLDER'], output_filename)
            
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(markdown_text)
            
            # 변환된 파일 다운로드
            return send_file(output_path, as_attachment=True, download_name=output_filename)
        
        except Exception as e:
            return jsonify({'error': f'변환 중 오류 발생: {str(e)}'}), 500
        
        finally:
            # 임시 파일 삭제
            try:
                os.remove(input_path)
                if os.path.exists(output_path):
                    pass  # 파일 다운로드 후 삭제해야 함
            except:
                pass
    
    return jsonify({'error': '허용되지 않는 파일 형식입니다.'}), 400


if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=5000)

