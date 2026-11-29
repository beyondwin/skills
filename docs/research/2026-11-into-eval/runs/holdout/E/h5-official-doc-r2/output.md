스킬이 컨텍스트에 로드되고 호출되는 흐름을 **뼈대** 깊이로 설명할게요. SKILL.md 내용이 이동하는 순서를 따라가요. 스킬을 만들고 배포하는 방법은 이번 설명에서 다루지 않아요.

# 스킬 로드와 호출 · 뼈대

## 한 줄

평소 컨텍스트에는 스킬의 **이름과 설명 목록**만 있어요. 사용자가 `/name`을 치거나 Claude가 Skill 도구를 부르는 순간에 **렌더링된 본문**이 메시지 하나로 들어오고, 그 뒤로 계속 대화에 남아요.

## 지도

1. **H1** — 발견: Claude Code가 위치별 `.claude/skills/`를 훑어서 스킬을 등록해요
2. **H2** — 목록: 이름과 `description`이 매 턴 컨텍스트에 실려요. 본문은 아직 실리지 않아요
3. **H3** — 호출: 사용자가 메시지 맨 앞에 `/name`을 쓰거나(H3a), Claude가 Skill 도구를 불러요(H3b)
4. **H4** — 렌더링: `` !`명령` ``을 실행하고 `$ARGUMENTS`를 치환해요. 그 턴에 한해 `allowed-tools` 권한이 적용돼요
5. **H5** — 주입과 유지: 렌더링 결과가 메시지 하나로 대화에 들어가 이후 턴에도 남아요. `context: fork`이면 서브에이전트로 가요(H5a)

```mermaid
sequenceDiagram
    participant U as 사용자
    participant CC as Claude Code
    participant FS as 스킬 폴더
    participant M as Claude 모델
    participant SA as 서브에이전트
    CC->>FS: H1: 세션 시작 때 위치별 SKILL.md 탐색과 등록
    CC->>M: H2: 이름과 description 목록만 컨텍스트에 실음
    alt 사용자가 메시지 맨 앞에 /name 입력
        U->>CC: H3a: /name 인자
    else Claude가 요청을 description과 맞춰 봄
        M->>CC: H3b: Skill 도구 호출
        CC-->>M: H3b: disable-model-invocation이면 차단
    end
    CC->>FS: H4: SKILL.md 읽기, 명령 실행, 인자 치환
    alt 기본 인라인 실행
        CC->>M: H5: 렌더링된 본문을 메시지 하나로 주입, 이후 턴에도 유지
    else context fork
        CC->>SA: H5a: 본문을 새 서브에이전트의 프롬프트로 전달
        SA-->>M: H5a: 결과만 대화로 돌아옴
    end
```

## 본문

스킬을 수십 개 깔아도 컨텍스트가 크게 늘지 않아요. 그런데 Claude가 어떤 스킬은 끝내 알아채지 못해요. 둘 다 같은 구조에서 나와요. 로드가 **목록(H2)**과 **본문(H5)** 두 단계로 나뉘어 있고, Claude가 자동으로 스킬을 고를 때 볼 수 있는 건 목록뿐이에요.

이 대화에서도 그대로 보여요. `/how-it-works`를 입력하자 이 스킬의 SKILL.md 본문이 메시지 하나로 들어왔어요(H5). 본문에 `$ARGUMENTS` 자리가 없어서 끝에 `ARGUMENTS: …` 줄이 붙어 있었고요(H4). `references/*.md`는 제가 Read로 직접 열기 전까지 컨텍스트에 없었어요.

**H1 발견**
- 시작 디렉터리부터 상위로 저장소 루트까지 올라가며 `.claude/skills/`를 읽어요. 여기에 enterprise, 개인(`~/.claude/skills`), `--add-dir`, 플러그인, claude.ai 동기화 스킬이 더해져요.
- 시작 디렉터리 **아래**에 있는 중첩 스킬은 시작할 때 로드되지 않아요. Claude가 그 하위 폴더의 파일을 처음 읽거나 고칠 때 등록돼요. 그전에는 `/` 메뉴에도 없고 이름으로 호출할 수도 없어요.
- 스킬 폴더는 감시되고 있어서, 세션 중에 추가하거나 고친 내용이 반영돼요. 안 보이면 `/reload-skills`를 써요.
- claude.ai 동기화 스킬은 백그라운드로 내려받아요. Claude는 그 스킬을 실제로 호출할 때만 다운로드를 기다려요.

**H2 목록**
- 항목마다 `description`과 `when_to_use`를 합쳐 **1,536자**에서 잘라요. 목록 전체의 예산은 모델 컨텍스트 창의 **1%**예요.
- 예산을 넘으면 **덜 호출된 스킬의 description부터** 빠지고 이름만 남아요. 이름만 남은 스킬은 키워드로 매칭되지 않아요.
- `disable-model-invocation: true`를 쓰면 description이 아예 컨텍스트에 실리지 않아요.
- `skillOverrides`로 `on`, `name-only`, `user-invocable-only`, `off` 중에서 목록 노출 수준을 고를 수 있어요.
- frontmatter YAML이 깨지면 메타데이터가 빈 채로 로드돼요. `/name`은 동작하지만 description 매칭은 안 돼요.

**H3 호출: 두 갈래**
- **H3a**: 사용자가 `/deploy staging`처럼 **메시지 맨 앞**에 이름을 쓰면 Claude Code가 바로 실행해요. 문장 중간에 쓴 `/deploy`는 실행이 아니라 **허락**이에요. Claude가 문맥을 보고 실제로 부를지 판단해요.
- 터미널에서는 `/a /b 인자`처럼 스킬을 여러 개 쌓을 수 있어요(첫 번째 + 최대 5개). `-p`나 Agent SDK에서는 첫 번째만 로드되고, 나머지 줄은 그 스킬의 인자가 돼요.
- `user-invocable: false`이면 `/` 메뉴에서 숨고 `/name`도 실행되지 않아요. Claude는 여전히 호출할 수 있어요.
- **H3b**: Claude가 목록의 description을 보고 Skill 도구를 불러요. 권한 규칙 `Skill(name)` 또는 `Skill(name *)`이 여기서 걸려요. deny에 `Skill`을 넣으면 모든 스킬이 막혀요.
- `disable-model-invocation`이 켜진 스킬을 Claude가 부르면 차단돼요. 예외는 사용자 메시지에 `/name`이 독립된 단어로 있을 때예요.

**H4 렌더링**
- `` !`git diff HEAD` `` 같은 줄은 **Claude가 보기 전에** 실행되고, 그 줄이 출력으로 바뀌어요.
- `$ARGUMENTS`, `$0`, `$1`, 이름 붙은 인자가 치환돼요. 인자를 받을 자리가 없으면 본문 끝에 `ARGUMENTS: <입력>`이 붙어요.
- `allowed-tools` 사전 승인과 `disallowed-tools` 제한은 **이 턴에만** 적용돼요. 사용자가 다음 메시지를 보내면 사라져요.
- `model` 필드는 사용자가 `/name`으로 실행했을 때만 적용돼요.
- 터미널이나 VS Code에서 쓰는 claude.ai 동기화 스킬과 MCP 스킬에서는 `!` 명령이 실행되지 않아요.

**H5 주입과 유지**
- 렌더링된 본문이 메시지 하나로 들어가 이후 턴에도 남아요. Claude Code는 이후 턴에 파일을 **다시 읽지 않아요**.
- 같은 스킬을 다시 부를 때 렌더링 결과가 같으면 "이미 로드됨" 메모만 붙어요. 인자나 `!` 명령 출력이 바뀌어 결과가 다르면 전체 본문이 다시 붙어요.
- 보조 파일(`reference.md`, `scripts/`)은 Claude가 직접 읽거나 실행할 때만 컨텍스트에 들어와요.
- 자동 컴팩션 뒤에는 스킬마다 가장 최근 호출본을 다시 붙이는데, **앞 5,000토큰**만 남겨요. 다시 붙는 스킬 전체가 **25,000토큰** 예산을 나눠 쓰고, 최근에 부른 스킬부터 채워요. 오래전에 부른 스킬은 통째로 빠질 수 있어요.
- **H5a**: `context: fork`이면 `agent` 타입(기본 `general-purpose`)의 새 서브에이전트가 본문을 프롬프트로 받아요. 대화 기록은 넘어가지 않아요. 기본은 백그라운드 실행이고, `-p`에서는 결과를 기다려요. 메인 대화에는 결과만 돌아와요.

**한 군데를 바꾸면 생기는 일**

| 바꾸는 것 | 걸리는 hop | 결과 |
| --- | --- | --- |
| `disable-model-invocation: true` | H2, H3b | 목록에서 빠지고, Claude의 자동 호출과 서브에이전트 preload가 막혀요 |
| `user-invocable: false` | H3a | 사용자는 실행할 수 없고 Claude는 여전히 호출할 수 있어요 |
| description에서 핵심 용도를 뒤에 둠 | H2 | 1,536자에서 잘리거나 예산 초과로 빠지면 매칭에 실패해요 |
| 스킬 수가 늘어남 | H2 | 매 턴 목록 비용이 늘고, 덜 쓰는 스킬의 description부터 빠져요 |
| 본문이 길어짐 | H5 | 매 턴 반복 비용이 들고, 컴팩션 뒤에는 앞부분만 남아요 |
| `context: fork` | H5a | 대화를 모르는 채로 실행돼서, 지침만 있고 할 일이 없으면 빈 결과가 나와요 |

**흔한 착각**
- **"SKILL.md를 고치면 진행 중인 작업에 바로 반영된다."** 목록과 다음 호출에는 반영돼요. 이미 대화에 들어간 본문은 그대로예요. 다시 호출해야 새 내용이 붙어요.
- **"`allowed-tools`는 스킬이 컨텍스트에 있는 동안 계속 유효하다."** 호출한 그 턴에만 유효해요.
- **"문장 중간에 `/deploy`를 쓰면 실행된다."** 허락일 뿐이에요. 실행은 메시지 맨 앞에 쓸 때만 돼요.
- **"`user-invocable: false`면 숨겨진다."** 숨는 건 사용자 쪽 메뉴뿐이에요. Claude의 호출까지 막으려면 `disable-model-invocation`이 필요해요.
- **"`context: fork`는 대화를 포크한다."** 아니에요. 대화 기록 없이 새 서브에이전트에서 돌아요.
- **"본문은 항상 호출될 때 로드된다."** `skills` 필드로 스킬을 preload한 서브에이전트에서는 시작할 때 본문 전체가 들어가요.

**출처에 대해**: 위 숫자와 동작은 `materials/docs/claude-code-skills.md`(특히 604–633행, 1259–1267행) 기준이에요. 이 대화에서 직접 확인한 건 `ARGUMENTS:` 덧붙임과 보조 파일이 Read 전까지 로드되지 않는 것 두 가지예요. 문서에 나온 버전 조건(v2.1.xxx)은 설치된 Claude Code 버전과 대조하지 않았어요.

## 지금 다루지 않은 것

- 같은 이름의 스킬이 충돌할 때의 우선순위(enterprise > 개인 > 프로젝트, 플러그인 네임스페이스)
- `` !`명령` `` 주입의 권한 검사와 실패 처리
- claude.ai 동기화 스킬의 이름 규칙과 frontmatter 처리
- 서브에이전트가 `skills` 필드로 스킬을 preload하는 쪽 흐름
- `paths` 필드가 파일 단위로 스킬을 활성화하는 방식(문서에 세부 동작이 적어서 이번에는 뺐어요)

다음: 흐린 홉 하나. **H3b**에서 Claude가 description을 보고 Skill 도구를 부를지 말지 판단하는 갈림길을 더 깊게 볼 수 있어요.