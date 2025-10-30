# PDF to Markdown 변환기

PDF 파일을 Markdown 형식으로 변환하는 웹 애플리케이션입니다.

## 주요 기능

- 📄 단일 PDF 파일 업로드 및 변환
- 📝 일반 텍스트 PDF 처리
- 🔍 스캔된 PDF용 OCR 지원
- ✨ 서식 보존 (제목, 문단 구조 등)

## 시스템 요구사항

### 필수 의존성
- Python 3.8 이상
- pip (Python 패키지 관리자)

### 외부 프로그램 (OCR 사용 시)
- **Tesseract OCR**: 한글 OCR 엔진
- **Poppler**: PDF를 이미지로 변환

## 설치 방법

### 1. Tesseract OCR 설치

#### Windows:
1. https://github.com/UB-Mannheim/tesseract/wiki 에서 설치 파일 다운로드
2. `tesseract-ocr-w64-setup-v5.x.x.exe` 설치
3. 한글 언어팩 설치 (선택사항, 'Korean' 검색)
4. 설치 경로 확인 (기본: `C:\Program Files\Tesseract-OCR`)

#### macOS:
```bash
brew install tesseract
brew install tesseract-lang  # 한글 지원
```

#### Linux (Ubuntu/Debian):
```bash
sudo apt-get update
sudo apt-get install tesseract-ocr
sudo apt-get install tesseract-ocr-kor  # 한글 지원
sudo apt-get install libtesseract-dev
```

### 2. Poppler 설치

#### Windows:
1. https://github.com/oschwartz10612/poppler-windows/releases 에서 다운로드
2. 압축 해제 후 `bin` 폴더를 PATH에 추가
3. 또는 `poppler-0.xx.0` 폴더를 시스템에 복사

#### macOS:
```bash
brew install poppler
```

#### Linux:
```bash
sudo apt-get install poppler-utils
```

### 3. 프로젝트 설정

```bash
# 의존성 패키지 설치
pip install -r requirements.txt
```

## 사용 방법

### 1. 애플리케이션 실행

```bash
python app.py
```

### 2. 웹 브라우저에서 접속

브라우저에서 다음 주소로 접속:
```
http://127.0.0.1:5000
```

### 3. PDF 파일 업로드

1. 파일 선택 버튼을 클릭하거나 파일을 드래그 앤 드롭
2. PDF 파일 선택
3. "변환 시작" 버튼 클릭
4. 변환이 완료되면 .md 파일이 자동으로 다운로드됩니다

## 프로젝트 구조

```
PDF2MD/
├── app.py                 # Flask 메인 애플리케이션
├── requirements.txt       # Python 의존성
├── README.md             # 사용 가이드
├── templates/
│   └── index.html        # 웹 인터페이스
├── static/
│   └── style.css         # 스타일시트
└── uploads/              # 임시 업로드 폴더 (자동 생성)
```

## 작동 방식

1. **텍스트 추출**: PyMuPDF를 사용하여 PDF에서 텍스트를 추출
2. **OCR 처리**: 텍스트가 거의 없는 경우 Tesseract OCR로 이미지에서 텍스트 추출
3. **Markdown 변환**: 추출된 텍스트를 서식과 함께 Markdown 형식으로 변환
4. **다운로드**: 변환된 .md 파일을 다운로드

## 문제 해결

### Tesseract 경로 오류
Windows에서 `tesseract` 명령을 찾을 수 없다는 오류가 발생하면:
```python
import pytesseract
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
```
이 코드를 `app.py`에 추가하세요.

### Poppler 경로 오류
Windows에서 `poppler` 명령을 찾을 수 없다면 `app.py`에서:
```python
from pdf2image import convert_from_path

# 경로 설정
convert_from_path(pdf_path, poppler_path=r'C:\path\to\poppler-xx.xx\bin')
```

## 라이선스

이 프로젝트는 MIT 라이선스를 따릅니다.

## 기여하기

버그 리포트나 기능 제안은 이슈로 등록해주세요.

