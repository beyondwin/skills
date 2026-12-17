# 로컬 링크

[English](../en/install-local.md) · [설치](installation.md) · [호환성](compatibility.md) · [안전과 개인정보](safety-and-privacy.md) · [검증](verification.md)

How It Works, API Guide, KWS Book Writer는 로컬 링크로 설치합니다. 저장소를 한 번 클론하고, 각 호스트의 스킬 폴더에서 클론 안 스킬 폴더로 가는 링크(심볼릭 링크)를 겁니다. 그러면 클론에서 `git pull` 한 번으로 모든 호스트가 함께 갱신됩니다.

여러 스킬을 설치할 때도 같은 클론을 사용하세요.

1. 이미 클론했다면 해당 저장소 루트로 이동하세요. 처음이라면 아래 명령으로 한 번만 클론하세요.
2. 사용할 스킬과 호스트 조합마다 아래 Python 블록을 한 번 실행하세요.
3. 새 대화에서 제품 README의 첫 요청 예시를 입력하세요.

```bash
git clone https://github.com/beyondwin/skills.git
cd skills
```

## Python 블록 실행법

블록의 인자는 둘입니다. 스킬 폴더(source)와 링크를 둘 곳(target)입니다. source가 스킬 폴더인지 확인하고, 같은 링크가 이미 있으면 성공으로 봅니다. 다른 링크, 깨진 링크, 파일, 폴더는 절대 바꾸지 않습니다. 실행 중에 target에 무언가 생기면 멈춥니다. target을 확인한 뒤 다시 실행하세요.

터미널에 [스킬과 호스트별 첫 줄](#스킬과-호스트별-첫-줄)(`python3 - ... <<'PY'`)을 쓰고, 다음 줄부터 블록을 그대로 붙여 넣은 뒤, 마지막 줄에 `PY`만 씁니다. 두 인자의 따옴표는 그대로 두세요.

<!-- how-it-works-local-links -->
```python
import os
import sys
from pathlib import Path

if len(sys.argv) != 3:
    raise SystemExit("usage: python3 - SOURCE TARGET")
source = Path(sys.argv[1]).expanduser().resolve(strict=True)
target = Path(os.path.abspath(os.path.expanduser(sys.argv[2])))
if not source.is_dir() or not (source / "SKILL.md").is_file():
    raise SystemExit("source must be a skill directory")
if target.is_symlink():
    try:
        same = target.resolve(strict=True) == source
    except (OSError, RuntimeError):
        same = False
    if same:
        print("already linked")
        raise SystemExit(0)
    raise SystemExit("refusing different or dangling link")
if target.exists():
    raise SystemExit("refusing existing file or directory")
target.parent.mkdir(parents=True, exist_ok=True)
try:
    target.symlink_to(source, target_is_directory=True)
except FileExistsError:
    raise SystemExit("target appeared during installation; inspect it before retrying")
print("linked")
```

## 스킬과 호스트별 첫 줄

사용할 호스트의 명령만 실행하세요. How It Works는 Codex에서
`~/.agents/skills/how-it-works`를 사용합니다. `~/.codex`에 중복 설치하지 마세요.
필요한 상위 폴더는 Python 블록이 만듭니다.

### [how-it-works](../../../skills/how-it-works/README.ko.md)

- Codex: `python3 - "$PWD/skills/how-it-works" "$HOME/.agents/skills/how-it-works" <<'PY'`
- Claude Code: `python3 - "$PWD/skills/how-it-works" "$HOME/.claude/skills/how-it-works" <<'PY'`

### [kws-api-guide](../../../skills/kws-api-guide/README.ko.md)

- Claude Code: `python3 - "$PWD/skills/kws-api-guide" "$HOME/.claude/skills/kws-api-guide" <<'PY'`

### [kws-book-writer](../../../skills/kws-book-writer/README.ko.md)

- Claude Code: `python3 - "$PWD/skills/kws-book-writer" "$HOME/.claude/skills/kws-book-writer" <<'PY'`

## 갱신과 제거

클론에서 `git pull`을 실행하면 연결된 모든 스킬이 함께 갱신됩니다.
제거하려면 해당 행의 확인 명령부터 실행하세요. 예상한 클론을 가리키는 심볼릭 링크일 때만
같은 행의 제거 명령을 실행하세요. 실제 폴더나 파일이면 중단하세요.

| 스킬과 호스트 | 먼저 확인 | 링크만 제거 |
| --- | --- | --- |
| how-it-works · Codex | `ls -ld ~/.agents/skills/how-it-works` | `unlink ~/.agents/skills/how-it-works` |
| how-it-works · Claude Code | `ls -ld ~/.claude/skills/how-it-works` | `unlink ~/.claude/skills/how-it-works` |
| kws-api-guide · Claude Code | `ls -ld ~/.claude/skills/kws-api-guide` | `unlink ~/.claude/skills/kws-api-guide` |
| kws-book-writer · Claude Code | `ls -ld ~/.claude/skills/kws-book-writer` | `unlink ~/.claude/skills/kws-book-writer` |

상위 `skills` 폴더나 홈 폴더를 지우지 마세요. 원격 스크립트를 셸에 파이프하지 말고, 확인하지 않은 설치를 바꾸지 마세요.
