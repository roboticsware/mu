# Antigravity → Claude Code 마이그레이션 인수인계 문서 (`mu64`)

> 작성일: 2026-12-08  
> 이 문서는 Antigravity 에이전트가 `C:\dev\mu\mu64` (및 `C:\Users\JJ\mu_code\esp32_lib` 동기화)에서 수행한 작업 이력과 컨텍스트를 Claude Code가 이어받아 작업할 수 있도록 정리한 인수인계 문서입니다.

---

## 1. 프로젝트 개요 & 기술 스택
- **프로젝트**: **Mu Editor Custom (RoboticsWare)** — 교육용 Python / Pygame Zero / Raspberry Pi Pico / ESP32(S3) 통합 IDE 포크
- **로컬 경로**: `C:\dev\mu\mu64` (상위 `C:\dev\mu\`에는 `mu32`, `mu64`, `mu64_py310`, `pup` 4개 Git 저장소가 존재하며, 현재 활성 개발 저장소는 **`mu64`**)
- **연관 저장소**: `C:\dev\mu\pup` (Windows MSI 패키저), `C:\dev\espzero`, `C:\dev\picozero`
- **기술 스택**:
  - Python 3.10 (Conda 환경: `py310`, `mu64`), PyQt5/PyQt6 호환 레이어, QScintilla
  - MicroPython 툴링: `esptool` (v5.2.0 호환), `mip` 패키지 관리자, 시리얼/REPL/파일 브라우저
  - 패키징: `pup` + WiX Toolset (Windows MSI), `1.3.4-win64.zip` / `1.3.4-win32.zip` 비트니스별 venv 휠 번들
  - 다국어 i18n: `gettext` (`mu/locale/ko/LC_MESSAGES/mu.po`, `uz` 등)

---

## 2. 빌드·실행·패키징 방법 (Windows / PowerShell)
```powershell
conda activate py310
cd C:\dev\mu\mu64
python run.py           # 로컬 개발 실행
make win64              # Windows 64-bit MSI 패키징 (pup 사용)
```
- **참고**: `1.3.4-win32.zip` / `1.3.4-win64.zip`처럼 비트니스별로 venv 휠 아카이브가 분리되어 있으므로 32/64비트 혼용 시 충돌이 방지됩니다 (`5f70298d`).

---

## 3. Antigravity 수행 작업 이력

### 2026-11-04 (대화 `a129fb1b`) — ESP32 / ESP32-S3 CAM 온라인·오프라인 펌웨어 플래셔
- `mu/interface/dialogs.py`: 오프라인 플래셔 디바이스 타입을 `Auto`, `ESP8266`, `ESP32`, `ESP32-S2`, `ESP32-S3`, `ESP32-C3` 등으로 확장 및 `esptool` v5.2.0 호환 대응.
- `mu/interface/esp_flasher/fetcher.py`: 온라인 자동 설치 목록에 **Freenove ESP32-S3 CAM (Camera)** 내장 MicroPython 펌웨어 추가.

### 2026-11-05 (대화 `fed21274`, `a3d4ce77`) — 패키지 관리자 UI 전면 개선, 리소스 동기화, venv 정리
1. **서드파티 패키지 관리자 UX 개선 (`a3d4ce77`)**:
   - `mu/interface/dialogs.py`, `mu/virtual_environment.py`:
     - 설치된 패키지별 개별 체크박스(업그레이드/삭제) + 신규 설치 동시 처리.
     - 작업 로그 창 닫기 시 어드민 다이얼로그로 복귀.
     - `Process.kill()` 추가로 패키지 설치/삭제 중 **취소(Cancel)** 기능 구현.
     - 언어 선택 `QComboBox`에 `setMaxVisibleItems(len(self.LANGUAGES))` 적용해 스크롤 없이 전체 17개 언어 표시.
     - 영어/한국어/우즈베크어 i18n 적용.
   - `mu/interface/mip_packages/logic.py`, `widget.py`: MicroPython 2단계 패키지 검색/설치 흐름 설계 및 구현.
2. **라이브러리/예제 리소스 동기화 및 venv 정리 (`fed21274`)**:
   - `mu/logic.py`: `DEFAULT_PICOZERO_LIB`(0.7.0 패키지 모듈) 및 `DEFAULT_ESP32_LIB`(`audio.py` 및 AI 비전/로봇 예제 포함) 분리·동기화, `C:\Users\JJ\mu_code\` 하위 디렉토리 병합 복사 오류 해결.
   - `.FAILED` / `.SUPERSEDED` venv 폴더 방치 문제 분석 및 정리 로직 연동 (`pup` MSI 업그레이드와 연계).

### 2026-11-28 ~ 12-03 (대화 `2410b306`, `5f70298d`, 커밋 `a70dbf0` ~ `c253bd7`)
3. **Pygame Zero & 파일 탐색기 UX 개선 (`2410b306`, 커밋 `a70dbf0`, `40220e0`, `79a9b99`, `910e6c0`)**:
   - `tidy_code` 크래시 수정 (`mu/logic.py`, `mu/modes/pygamezero.py`).
   - 다중 디바이스 연결 시 포트별 구분 표시 (`mu/logic.py`).
   - 파일 브라우저 드래그&드롭 다중 파일/폴더 지원 (`mu/modes/base.py`, `mu/interface/panes.py`).
   - Pygame Zero 패키징 시 기존 실행파일 덮어쓰기 방지, 성공 후 `dist` 폴더 자동 열기, `Package` 버튼 한국어 번역 불일치 수정 (`mu.po`).
   - 새 파일인 경우 디바이스 직접 저장 지원 (`a70dbf0`), ESP/Pico 플래셔 핫플러그 감지·자동 새로고침 (`79a9b99`), 커스텀 펌웨어 로딩 통합 (`3ef826d`), 공유 메모리 에러·플래셔 스레드 크래시 방지 및 contrib `esptool` fallback (`9a10406`).
4. **호환 레이어, 비트니스별 휠, ESP32 REPL 정리, 오디오 파형 모니터 (`5f70298d`, 커밋 `c6d34b7`, `c253bd7`)**:
   - PyQt 호환 레이어 보강 및 비트니스별 휠 zip(`1.3.4-win32.zip`/`win64.zip`) 자동 구분.
   - ESP32-S3 파일 브라우저 사용 직후 코드 실행 시 PSRAM 부트 로그로 멈추는 현상 및 Raw REPL 깨진 특수문자(`>`) 출력 정리.
   - **Python 3 / ESP32 모드 자동 팝업 INMP441 오디오 스펙트럼/파형 모니터 UI** 구현 (`c6d34b7`).
   - 내장 `espzero` `0.1.2` 업그레이드 (`c253bd7`) 및 `picozero` `0.7.1` 반영 (`3e6f207`).

---

## 4. 주요 설계 결정·주의사항·알려진 이슈
- **내장 리소스 동기화**: `espzero` / `picozero` 버전을 올릴 때 `mu/resources/esp32/espzero/`, `mu/resources/pico/picozero/` 파일 복사뿐 아니라 **`mu/logic.py`의 `DEFAULT_ESP32_LIB` / `DEFAULT_PICOZERO_LIB` 목록**도 반드시 함께 갱신해야 `mu_code` 동기화 누락이 생기지 않습니다.
- **설치 직후 Hang 주의**: Windows MSI 설치 후 첫 실행 시 venv 생성 및 `mu_code` 동기화 과정이 오래 걸리거나 에러가 날 수 있으므로 `%LOCALAPPDATA%\python\mu\Logs\mu.log`를 먼저 확인하세요.
- **3개 하위 폴더 구분**: `C:\dev\mu\mu64`가 메인이며, `mu64_py310`은 2026-04 PyQt6 전환 브랜치, `mu32`는 2025-03 구형 32비트 빌드용입니다.

---

## 5. 미완료 작업 / 다음 할 일
- 현재 `mu64` 최신 커밋(`c253bd7`, 2026-12-03)까지 반영 완료.
- 향후 릴리즈 시 `make win64` MSI 빌드 및 `pup` 업그레이드/venv 정리 플로우 최종 설치 테스트 권장.

---

## 6. 사용자 선호 및 작업 규칙
- **즉시 적용**: Fast 모드에서는 확인 없이 수정 적용 (단, 원인 분석만 요청할 때는 분석 먼저 보고).
- **최소 변경 원칙**: 기존 Mu 코어를 불필요하게 크게 개조하지 않고 최소 변경으로 해결.
- **3개국어 i18n**: UI 문자열 추가/수정 시 영어·한국어·우즈베크어 번역을 함께 반영.
