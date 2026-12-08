# CLAUDE.md — Antigravity → Claude Code 인수인계 문서

- **작성일**: 2026-12-09 (Windows 측 `ANTIGRAVITY_MIGRATION.md` 통합 반영)
- **레포지토리**: `roboticsware/mu` (upstream: `mu-editor/mu`)
- **로컬 경로**:
  - **macOS**: `/Users/comseong/dev/mu`
  - **Windows**: `C:\dev\mu\mu64` (상위 `C:\dev\mu\` 내 `mu32`, `mu64`, `mu64_py310`, `pup` 4개 저장소 중 활성 개발 저장소)
- **Antigravity 대화 이력**:
  - **macOS**: 11개 대화 / 5,566 스텝 (최근 대화 2026-12-02)
  - **Windows**: 5개 대화 (`a129fb1b`, `fed21274`, `a3d4ce77`, `2410b306`, `5f70298d` / 2026-11-04 ~ 2026-12-03, `C:\Users\JJ\mu_code\esp32_lib` 동기화 포함)
- **최근 커밋**: `b9b02df` (`docs: add Antigravity to Claude Code migration guide`, `ANTIGRAVITY_MIGRATION.md` 추가) / 코드 최신 커밋 `c253bd7` (2026-12-03)

---

## 1. 프로젝트 개요

초보자용 Python 코드 에디터 **Mu Editor**의 RoboticsWare 커스텀 포크(`__version__ = "1.3.5"` — Python / Pygame Zero / Raspberry Pi Pico / ESP32·ESP32-S3·ESP8266 통합 IDE 포크)입니다. 기본 Mu 기능 외에 Pygame Zero(`pgzhelper`, PyInstaller 패키징), Raspberry Pi Pico(`picozero`, 온라인 UF2 플래셔, `mip` 패키지 관리자, 확장 파일 탐색기), ESP32/ESP8266(`espzero`, 온라인/오프라인·커스텀 TFLM/카메라 펌웨어 플래셔, 라이브 비디오 스트리밍, 오디오 스펙트럼/파형 UI), 다국어(한국어 `ko`, 우즈베크어 `uz_UZ`) 지원 등을 포함합니다.

### 기술 스택
- **언어 / 런타임**: Python 3.10 기준 (`setup.py`상 `>=3.7,<3.14`; macOS/Windows 모두 로컬 Conda 환경 `py310` — Windows는 `mu64` 병행 — 및 CI `3.10` 사용)
- **GUI**: PyQt6 (`PyQt6==6.6.0`, `PyQt6-Qt6==6.6.0`, `PyQt6-QScintilla==2.14.1`, `PyQt6-Charts==6.6.0`; PyQt5/PyQt6 호환 레이어 포함, 32-bit Windows만 PyQt5 사용)
- **에디터 / 하드웨어 통신**: `jedi>=0.18.0`(동적 자동완성), `pyserial~=3.5`, `adafruit-board-toolkit~=1.1`, `esptool>=4.0`(v5.2.0 호환 대응, 미설치 시 내장 `mu.contrib.esptool` 폴백), `qtconsole==4.7.7`, `mip` 패키지 관리자, 시리얼/REPL/파일 브라우저
- **포맷터 / 린터 / 테스트**: `black>=22.1.0`, `flake8>=3.8.3`, `pytest`, `pytest-cov`, `pytest-random-order`
- **패키징 / i18n**:
  - **macOS**: `pup` (`.dmg`)
  - **Windows**: `make.py` + `pup` + WiX Toolset (`win32`/`win64` `.msi`), 비트니스별 venv 휠 번들 (`1.3.4-win64.zip` / `1.3.4-win32.zip`)
  - **다국어 i18n**: `babel` + `gettext` (`mu/locale/ko/LC_MESSAGES/mu.po`, `uz_UZ` 등 `.po` ↔ `.mo`)

### 연관 레포지토리 및 워크스페이스
- **macOS**:
  - [`mu.code-workspace`](file:///Users/comseong/dev/mu/mu.code-workspace): `.` (`/Users/comseong/dev/mu`)와 `../espzero` (`/Users/comseong/dev/espzero`)를 멀티 루트로 묶어 관리
- **Windows**:
  - `C:\dev\mu\mu64` (메인 활성 저장소), `C:\dev\mu\mu64_py310` (2026-04 PyQt6 전환 브랜치), `C:\dev\mu\mu32` (2025-03 구형 32비트 빌드용), `C:\dev\mu\pup` (Windows MSI 패키저)
  - 연관 라이브러리 로컬 저장소: `C:\dev\espzero`, `C:\dev\picozero`
  - 사용자 코드 동기화 경로: `C:\Users\JJ\mu_code\` (예: `C:\Users\JJ\mu_code\esp32_lib`)
- **공통 미러링·연동 저장소**:
  - 미러링되는 외부 사용자 라이브러리(`update_user_libs.py`로 `mu/resources/`에 동기화): `espzero`, `picozero`, `pgzhelper`, `nethelper`
  - 연동 커스텀 펌웨어 저장소: `roboticsware/esp32s3-tflm-micropython` (ESP 온라인 플래셔 커스텀 소스 테스트/지원 대상)

---

## 2. 디렉토리 구조 및 핵심 파일

```text
/Users/comseong/dev/mu/  (Windows 활성 경로: C:\dev\mu\mu64\)
├── CLAUDE.md                       # 통합 인수인계 문서 (본 문서)
├── ANTIGRAVITY_MIGRATION.md        # Windows 측 마이그레이션 원본 기록 (b9b02df에서 git pull로 추가)
├── run.py                          # 로컬 개발 실행 진입점
├── setup.py / setup.cfg            # 패키지 정의 및 의존성 (PyQt6, jedi, vision extra 등)
├── Makefile / make.py              # 실행, 테스트, 번역(.po/.mo), win64/macos 패키징
├── MANIFEST.in                     # 리소스 디렉토리 recursive-include 설정
├── update_user_libs.py             # 외부 라이브러리(espzero, picozero 등) 리소스 미러링 스크립트
├── mu.code-workspace               # VS Code 워크스페이스 (., ../espzero)
├── .github/workflows/
│   ├── build.yml                   # macos-13 / windows-2022 Python 3.10 빌드 CI
│   └── test.yml / codeql.yml       # 테스트 및 보안 분석 CI
├── docs/
│   └── ESP_CUSTOM_FIRMWARE.md      # ESP 커스텀 펌웨어 매니페스트/오프셋 가이드
├── mu/
│   ├── __init__.py                 # 메타데이터 및 __version__ ("1.3.5")
│   ├── app.py                      # 앱 부트스트랩, 단일 인스턴스(QSharedMemory), 자동 크래시 리포트
│   ├── logic.py                    # 에디터 코어 로직, 저장 흐름, 파일매니저/장치 이벤트, DEFAULT_*_LIB 동기화
│   ├── virtual_environment.py      # 사용자 가상환경 생성, 휠(wheels) 설치 및 .FAILED/.SUPERSEDED 정리
│   ├── mu_debug.py                 # 디버거 프로세스 진입점 (MU_LANG 지원)
│   ├── debugger/runner.py          # 디버거 런타임 (MU_LANG 기반 i18n 초기화)
│   ├── contrib/                    # microfs.py, 내장 esptool 폴백 등
│   ├── wheels/                     # 사용자 venv용 휠 다운로드 및 비트니스별 패키징
│   ├── interface/
│   │   ├── main.py                 # 메인 윈도우, [Device] 파일 열기/저장 팝업, 오디오/비디오 패널 연동
│   │   ├── panes.py                # REPL, 파일 탐색기(PC/장치), 플로터, 오디오 스펙트럼/파형 UI 등
│   │   ├── editor.py               # QScintilla 에디터, Jedi 백그라운드 자동완성(CompletionWorker)
│   │   ├── dialogs.py              # AdminDialog (패키지 관리자, 플래셔 탭, 오프라인 플래셔)
│   │   ├── esp_flasher/            # ESP32/8266 온라인/커스텀 펌웨어 fetcher, flasher, dialog
│   │   ├── pico_flasher/           # Pico 온라인 UF2 fetcher(Thonny 데이터 소스), flasher, dialog
│   │   └── mip_packages/           # MicroPython 패키지 관리자(mip) UI (logic.py, widget.py)
│   ├── modes/
│   │   ├── base.py                 # MicroPythonMode, 비동기 어댑티브 딜레이 REPL 핸드셰이크, FileManager
│   │   ├── esp.py                  # ESP 모드 (비디오 스트리밍, 오디오 스펙트럼, 연결 해제 처리)
│   │   ├── pico.py / microbit.py   # Pico / micro:bit 모드
│   │   ├── python3.py              # Python3 모드 (오디오 스펙트럼 UI 지원 포함)
│   │   ├── pygamezero.py           # Pygame Zero 모드 (디버깅, PyInstaller 패키징 지원)
│   │   └── debugger.py             # 디버거 모드 (MU_LANG 환경변수 전달)
│   ├── locale/                     # ko, uz_UZ 등 다국어 .po / .mo 카탈로그
│   └── resources/                  # esp32(espzero), pico(picozero), pygamezero, neopia, web 리소스
└── tests/                          # pytest 테스트 스위트 (interface/, modes/, virtual_environment/ 등)
```

---

## 3. Antigravity 주요 작업 이력 (macOS · Windows 통합)

### (1) Python 3.10 전환, PyQt6 호환성 및 가상환경 안정화 (2026-04 ~ 2026-06)
- **의존성 통합 다운로드**: `mu/wheels/__init__.py`에서 `Flask`와 `neopia`의 `click` 버전 충돌을 피하도록 `pip download`를 통합 실행하고, Conda 환경변수 누수 격리 및 상세 에러 리포팅을 추가했습니다.
- **PyQt6 마이그레이션 수정**: `mu/interface/panes.py`의 `menu.addAction(text, slot, shortcut)` 호출을 `QAction` 명시 생성 방식으로 변경하고, `mu/interface/editor.py`에서 `annotationDisplay().value`를 사용하도록 수정해 코드 감사 오류를 해결했습니다.
- **CI Python 3.10 업그레이드**: `.github/workflows/build.yml`을 Python `3.10` 기준으로 통일해 `macos-13` 및 `windows-2022` 빌드를 복구했습니다.

### (2) Pygame Zero 디버깅 및 디버거 다국어(`MU_LANG`) 지원 (2026-04)
- Pygame Zero 모드 디버깅 동작을 점검하고, 하위 디버거 프로세스(`mu/modes/debugger.py` → `mu/mu_debug.py` / `mu/debugger/runner.py`)로 `MU_LANG` 환경변수를 전달해 콘솔 메시지도 선택 언어(`uz_UZ`, `ko` 등)로 출력되도록 개선했습니다.

### (3) Jedi 기반 동적 자동완성 도입 (2026-04)
- `setup.py`에 `jedi>=0.18.0`을 추가하고 `mu/interface/editor.py`에 `CompletionWorker`(`QThread`)를 구현해 `picozero` 등 동적 모듈/멤버 자동완성을 지원했습니다.

### (4) 시리얼 핸드셰이크 통합 및 파일 탐색기/장치 파일 편집 구현 (2026-04 ~ 2026-11)
- **비동기 어댑티브 딜레이 핸드셰이크**: `mu/modes/base.py`의 `REPLConnection.execute()`에 명령별 비동기 지연(리부트 `300ms`, 인터럽트/RAW 진입 `50ms`, 일반 `2ms`)을 적용해 무한 루프 중에도 실행/파일 작업이 안정적으로 동작하도록 개선했습니다(`tests/modes/test_base.py` 61개 통과).
- **PC/장치 파일 탐색기 고도화 및 직접 편집**:
  - 폴더 탐색, 생성, 이름 변경, 드래그 앤 드롭 이동, 디렉토리 색상 구분, 빈 디렉토리 진입 및 `./` 접두사 `os.stat` 정규화 버그를 수정했습니다.
  - 장치 파일 더블클릭 시 `.device_files/<uuid>/` 임시 캐시로 투명 다운로드해 `[Device]` 탭으로 편집·저장(Thonny 방식)하도록 구현했습니다(`a768a92` 파일 열림 상태 종료 시 행 수정 포함).
  - 장치 연결 상태에서 새 파일 저장 시 장치/컴퓨터 선택 팝업(`choose_save_destination()`) 및 실행 중 자동 정지 처리(`a70dbf0`).
  - USB 분리 시 `connected_devices.device_disconnected` 시그널로 UI 상태를 복구하도록 `logic.py`, `modes/base.py`, `esp.py`, `microbit.py`를 연결했습니다.

### (5) ESP32-S3 CAM 플래셔, 패키지 관리자 UI 및 리소스/venv 동기화 (2026-11-04 ~ 11-05, Windows 대화 `a129fb1b`, `fed21274`, `a3d4ce77`)
- **ESP32 / ESP32-S3 CAM 온라인·오프라인 플래셔 (`a129fb1b`)**:
  - `mu/interface/dialogs.py`: 오프라인 플래셔 디바이스 타입을 `Auto`, `ESP8266`, `ESP32`, `ESP32-S2`, `ESP32-S3`, `ESP32-C3` 등으로 확장하고 `esptool` v5.2.0 호환 대응을 추가했습니다.
  - `mu/interface/esp_flasher/fetcher.py`: 온라인 자동 설치 목록에 **Freenove ESP32-S3 CAM (Camera)** 내장 MicroPython 펌웨어를 추가했습니다.
- **서드파티 패키지 관리자 & `mip` UI 전면 개선 (`a3d4ce77`)**:
  - `mu/interface/dialogs.py`, `mu/virtual_environment.py`: 설치된 패키지별 개별 체크박스(업그레이드/삭제) + 신규 설치 동시 처리, 작업 로그 창 닫기 시 어드민 다이얼로그 복귀, `Process.kill()` 기반 설치/삭제 **취소(Cancel)** 기능을 구현했습니다.
  - 언어 선택 `QComboBox`에 `setMaxVisibleItems(len(self.LANGUAGES))`를 적용해 스크롤 없이 전체 17개 언어를 표시하고, 영어·한국어·우즈베크어 i18n을 적용했습니다.
  - `mu/interface/mip_packages/logic.py`, `widget.py`: MicroPython 2단계 패키지 검색/설치 흐름을 설계·구현했습니다.
- **라이브러리/예제 리소스 동기화 및 venv 정리 (`fed21274`)**:
  - `mu/logic.py`: `DEFAULT_PICOZERO_LIB`(0.7.0 패키지 모듈) 및 `DEFAULT_ESP32_LIB`(`audio.py` 및 AI 비전/로봇 예제 포함)를 분리·동기화하고, `C:\Users\JJ\mu_code\` 하위 디렉토리 병합 복사 오류를 해결했습니다.
  - `.FAILED` / `.SUPERSEDED` venv 폴더 방치 문제를 분석해 정리 로직을 연동했습니다(`pup` MSI 업그레이드와 연계).

### (6) 패키징, 리소스 정비, 한국어/우즈베크어 i18n 및 v1.3.5 릴리즈 (2026-11)
- `setup.py`에서 무거운 `vision` 패키지(`opencv-*`, `mediapipe`)를 `extras_require["vision"]`으로 분리해 macOS `dmgbuild` 디스크 용량 초과를 해결(`64fc69d`), `MANIFEST.in`을 `recursive-include`로 정리(`d540d14`).
- `update_user_libs.py`로 `espzero`/`picozero`를 `mu/resources/esp32/espzero`, `mu/resources/pico/` 구조에 맞게 동기화하고 추가 라이브러리 파일(`f74336a`) 및 `picozero` `0.7.1`(`3e6f207`)을 반영했습니다.
- `ko`, `uz_UZ` 번역 누락분 보완 및 우즈베크어 오역 수정(`f534ade`), 미처리 크래시 GitHub 이슈 자동 리포팅 구현(`37d856b`), `v1.3.5` 태그(`3e6f207`) 배포.

### (7) Pico/ESP 플래셔 고도화, 크래시 수정, Windows/Pygame Zero UX 개선 및 오디오 스펙트럼 UI (2026-11-28 ~ 2026-12-03, Windows 대화 `2410b306`, `5f70298d`)
- **Pico 온라인 플래셔(`mu/interface/pico_flasher/`)**: Thonny의 `micropython-variants-uf2.json` 데이터 소스로 Pico/Pico W/Pico 2 `.uf2` 다운로드 및 BOOTSEL 드라이브(`RPI-RP2`/`RP2350`) 복사 구현.
- **ESP 커스텀 플래셔 통합 및 핫플러그 감지**:
  - `3ef826d`: 커스텀 펌웨어 로드를 `Fetch Versions` 동작에 통합.
  - `79a9b99`: ESP/Pico 플래셔 모두 `QTimer` 기반 USB/BOOTSEL 핫플러그 자동 감지 및 갱신으로 통일(`test_esp_flasher.py` 테스트 추가).
- **Pygame Zero & 파일 탐색기 UX 개선 (`2410b306`, `a70dbf0`, `40220e0`)**:
  - `tidy_code` 크래시 수정(`mu/logic.py`, `mu/modes/pygamezero.py`), 다중 디바이스 연결 시 포트별 구분 표시(`mu/logic.py`), 파일 브라우저 드래그&드롭 다중 파일/폴더 지원(`mu/modes/base.py`, `mu/interface/panes.py`).
  - Pygame Zero 패키징 시 기존 실행파일 덮어쓰기 방지, 성공 후 `dist` 폴더 자동 열기, `Package` 버튼 한국어 번역 불일치 수정(`mu.po`).
- **크래시 수정 및 이슈 정리 (`9a10406`)**:
  - `mu/interface/esp_flasher/dialog.py`: 커스텀 URL 입력 후 Enter 시 기본 OK 버튼으로 다이얼로그가 닫히며 `QThread`가 파괴(`SIGABRT`)되는 현상을 `eventFilter` 및 `_ACTIVE_THREADS` 추적으로 수정.
  - `mu/interface/esp_flasher/flasher.py`: `esptool` 미설치 시 `mu.contrib.esptool` 폴백 추가.
  - `mu/app.py`: Windows 중복 실행 시 `QSharedMemory.create(8)` 실패로 인한 `NoneType` 슬라이싱 크래시(`#13`) 방어 및 기존 `[Auto Crash]` 이슈 `#10`~`#17` 일괄 Close.
- **호환 레이어, 비트니스별 휠, ESP32 REPL 정리 및 오디오 스펙트럼 UI (`5f70298d`, 커밋 `910e6c0`, `c6d34b7`, `c253bd7`)**:
  - `910e6c0`: UI 다이얼로그(`mu/interface/dialogs.py`) 및 가상환경 관리(`mu/virtual_environment.py`) 보강.
  - PyQt 호환 레이어 보강 및 비트니스별 venv 휠 아카이브(`1.3.4-win32.zip` / `1.3.4-win64.zip`) 자동 구분으로 32/64비트 혼용 충돌 방지.
  - ESP32-S3 파일 브라우저 사용 직후 코드 실행 시 PSRAM 부트 로그로 멈추는 현상 및 Raw REPL 깨진 특수문자(`>`) 출력 정리.
  - `c6d34b7`: **Python 3 / ESP32 모드 자동 팝업 INMP441 오디오 스펙트럼/파형 모니터 UI** 구현(`main.py`, `panes.py`, `modes/python3.py`, `modes/esp.py`, `ko`/`uz_UZ` 번역 갱신).
  - `c253bd7`: `espzero` 리소스를 `0.1.2`로 업그레이드(`audio.py`, `vision.py` 등 33개 파일).
  - `b9b02df`: Windows 측 마이그레이션 가이드 [`ANTIGRAVITY_MIGRATION.md`](file:///Users/comseong/dev/mu/ANTIGRAVITY_MIGRATION.md) 커밋 및 `origin/master` 반영.

---

## 4. 현재 상태 및 이어서 할 작업

- **현재 브랜치 / Git 상태**: `master` (`origin/master`와 동기화됨)
  - **최신 커밋**: `b9b02df` (`docs: add Antigravity to Claude Code migration guide`) — 직전 코드 커밋은 `c253bd7` (`Upgrade espzero to 0.1.2`)
  - **macOS 워킹 트리 상태 (`/Users/comseong/dev/mu`)**: `git pull`로 [`ANTIGRAVITY_MIGRATION.md`](file:///Users/comseong/dev/mu/ANTIGRAVITY_MIGRATION.md)가 추가되었고, 통합 갱신된 `CLAUDE.md`가 로컬에 반영된 상태(커밋 전)입니다. 로컬 디스크의 `build/`, `dist/`, `mu_editor.egg-info/`는 gitignore 상태로 유지됩니다.
- **현재 버전 표기**: `mu/__init__.py`의 `__version__`은 `"1.3.5"`이며, `v1.3.5` 태그(`3e6f207`) 이후 코드 커밋 7개(`c1ebb4b` ~ `c253bd7`) 및 문서 커밋 1개(`b9b02df`)가 추가된 상태입니다.
- **남은 항목 / 확인 필요 사항**:
  1. **오픈 GitHub 이슈**: 수동 등록된 리팩토링 이슈 `#7`만 오픈 상태로 남아 있습니다 (`[Auto Crash]` 이슈 `#10`~`#17`은 2026-12-02 클로우즈 완료).
  2. **오디오 스펙트럼 UI & `espzero 0.1.2` 검증**: 최신 커밋(`c6d34b7`, `c253bd7`)에 대한 `python3`/`esp` 모드 실기기·유닛 테스트 및 다음 릴리즈(예: 1.3.6) 버전업 여부 결정.
  3. **Windows MSI 최종 설치 테스트**: 향후 릴리즈 시 `C:\dev\mu\mu64`에서 `make win64` MSI 빌드 및 `pup` 업그레이드 / venv 정리 플로우 최종 설치 테스트 권장.
  4. **`Makefile` `check` 타겟**: 현재 `Makefile` 70행이 `check: clean # temporary for a build`로 되어 있어 `black`, `flake8`, `coverage`를 건너뛰도록 임시 변경된 상태입니다. PR/릴리즈 전 원래 체크 복구 또는 별도 검증 실행 여부를 확인하세요.
  5. **Apple Silicon CI 빌드**: `.github/workflows/build.yml`은 현재 `macos-13`(x86_64)와 `windows-2022`만 빌드합니다(필요 시 `macos-14` 매트릭스 추가 가능).

---

## 5. 개발·빌드·테스트·패키징 명령어

### macOS (`/Users/comseong/dev/mu`, bash/zsh)
```bash
cd /Users/comseong/dev/mu
conda activate py310          # README.rst 안내는 env 이름 'mu', 로컬 개발 환경은 'py310' 사용
pip install -e ".[dev]"       # 개발/테스트/번역/패키징 의존성 설치
python run.py                 # Mu 에디터 실행 (또는 virtualenv 활성 상태에서 make run)
make macos                    # 휠 수집 + pup 패키징 + Info.plist 권한(카메라/마이크) 삽입 + DMG 생성
```

### Windows (`C:\dev\mu\mu64`, PowerShell)
```powershell
conda activate py310          # 또는 mu64 환경
cd C:\dev\mu\mu64
python run.py                 # 로컬 개발 실행
make win64                    # Windows 64-bit MSI 패키징 (pup + WiX Toolset 사용)
```
> **참고**: Windows에서는 `1.3.4-win32.zip` / `1.3.4-win64.zip`처럼 비트니스별로 venv 휠 아카이브가 분리되어 있으므로 32/64비트 혼용 시 충돌을 방지해야 합니다.

### 테스트·코드 검사·번역·리소스 동기화 (공통)
```bash
pytest -v --random-order                              # 전체 테스트 (Makefile: make test)
pytest tests/interface/test_esp_flasher.py            # 특정 모듈 테스트
python make.py flake8                                 # flake8 린트 검사 (make flake8)
python make.py tidy                                   # black 포맷팅 (make tidy)

make translate_begin LANG=ko                          # .po 템플릿 갱신 (ko 또는 uz_UZ)
make translate_done LANG=ko                           # .po -> .mo 컴파일
make translate_test LANG=ko                           # 컴파일 후 해당 언어로 Mu 실행

python update_user_libs.py espzero                    # 단일 라이브러리 미러링 (all, picozero, pgzhelper, nethelper)
```
> **주의**: `make test`, `make coverage`, `make run` 등은 내부적으로 `clean` 타겟을 먼저 실행해 `build/`, `dist/`, `mu/wheels/*.zip` 등을 삭제합니다. 로컬 빌드 산출물을 유지해야 할 때는 `pytest`나 `python run.py`를 직접 실행하세요.

---

## 6. 설계 주의사항, 연관 저장소 동기화 & 작업 컨벤션

### 연관 저장소 및 내장 리소스 동기화 체크리스트
- `espzero` / `picozero` / `pgzhelper` / `nethelper` 버전을 올릴 때 다음 항목을 순서대로 함께 갱신하세요:
  1. `python update_user_libs.py <라이브러리|all>`로 `mu/resources/esp32/espzero/`, `mu/resources/pico/picozero/` 등 파일 미러링
  2. **`mu/logic.py`의 `DEFAULT_ESP32_LIB` / `DEFAULT_PICOZERO_LIB` 목록 반드시 함께 갱신** — 미갱신 시 사용자 `mu_code`(예: `C:\Users\JJ\mu_code\esp32_lib`) 동기화 누락 발생
  3. 로컬 연관 저장소 확인: macOS(`/Users/comseong/dev/espzero`), Windows(`C:\dev\espzero`, `C:\dev\picozero`, `C:\dev\mu\pup`)
  4. 필요 시 `python make.py` / `update_user_libs.py` 반영 후 번역(`.po`/`.mo`) 및 테스트 재실행

### 플랫폼·아키텍처 주의사항
- **Windows 설치 직후 Hang/오류 확인**: Windows MSI 설치 후 첫 실행 시 venv 생성 및 `mu_code` 동기화 과정이 오래 걸리거나 에러가 날 수 있으므로 `%LOCALAPPDATA%\python\mu\Logs\mu.log`를 먼저 확인하세요.
- **Windows 하위 4개 폴더 구분**: `C:\dev\mu\mu64`가 메인 활성 저장소이며, `mu64_py310`은 2026-04 PyQt6 전환 브랜치, `mu32`는 2025-03 구형 32비트 빌드용, `pup`은 Windows MSI 패키저입니다.
- **PyQt6 주의**: `menu.addAction(text, slot, shortcut)` 단축 문법이 제거되었으므로 `QAction`을 명시적으로 생성해야 하며, Qt enum을 정수로 넘길 때는 `int(enum)` 대신 `.value` 속성을 사용해야 합니다.

### 환경변수 및 보안 주의사항
- GitHub API 레이트 리밋 회피용 토큰은 코드에 하드코딩하거나 문서에 원문을 기록하지 말고 `GITHUB_TOKEN`, `GH_TOKEN` 환경변수 또는 `gh auth token`을 사용하세요 (`update_user_libs.py` 참조).
- 디버거 프로세스 언어 전달: `MU_LANG` (예: `uz_UZ`, `ko`)
- ESP 커스텀 펌웨어 기본 매니페스트 오버라이드: `MU_ESP_CUSTOM_MANIFEST_URL` (자세한 내용은 [docs/ESP_CUSTOM_FIRMWARE.md](file:///Users/comseong/dev/mu/docs/ESP_CUSTOM_FIRMWARE.md) 참고)

### 사용자 선호 및 작업 규칙
- **즉시 적용**: Fast 모드에서는 확인 없이 코드 수정을 적용하세요 (단, 원인 분석만 요청할 때는 분석을 먼저 보고).
- **최소 변경 원칙**: 기존 Mu 코어를 불필요하게 크게 개조하지 않고 최소 변경으로 해결하세요.
- **3개국어 i18n**: UI 문자열 추가/수정 시 영어·한국어(`ko`)·우즈베크어(`uz_UZ`) 번역을 함께 반영하세요.
