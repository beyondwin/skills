## 결론

- **위협 분류는 조건부로 타당합니다.** "벤인 작성자가 실수로 남긴 결함"을 보는 틀로는 쓸 만합니다. 하지만 skill 공급망 위협의 완전한 분류로 보기는 어렵습니다. 다섯 노출점(①~⑤)은 서로 종류가 다른데 한 줄로 늘어놓았습니다. 가장 큰 실측 위협인 ⑤ agent-shell 경로는 skill의 결함이 아니라 호스트 런타임의 결함입니다.
- **방법론은 정적 분석 쪽이 탄탄합니다.** 전수 수동 census, recall 측정, 2인 라벨링을 갖췄습니다. 반면 헤드라인 수치(48.5%, 5.0%, 21/22 대 3.0%)는 실험 조건에 크게 기대고, 분모가 서로 달라 바로 비교할 수 없습니다.
- **여러분 구조에 주는 핵심 교훈**은 skill 코드를 보는 것보다 각 호스트(Claude Code, Codex)가 skill 명령을 셸로 어떻게 실행하는지가 더 중요하다는 점입니다. 또 symlink 구조에서 "게시 시점"에 해당하는 commit/link 시점에 검사를 거는 것입니다.

## 동작 / 구조: 논문의 위협 모델

1. 공격자는 에이전트가 처리하는 외부 콘텐츠(웹, 문서, 메일)만 통제합니다. skill, registry, LLM은 건드리지 못합니다 (§2.2, L169-177).
2. 에이전트는 SKILL.md의 usage 블록(`--to <city>` 같은 형태)을 보고, 그 콘텐츠로 자리표시자를 채운 명령 `A(c)`를 만듭니다.
3. 호스트는 이 명령을 `bash -c`로 실행합니다. 이때 `$(…)`가 **skill이 실행되기 전에** 확장되면 ⑤ agent-shell 경로가 됩니다.
4. 인자가 skill에 그대로 도달하면 두 갈래로 나뉩니다. 하나는 ② 1st-party sink(`os.system`, `eval`)입니다. 다른 하나는 ① CVE가 있는 의존성의 vulnerable function입니다.
5. 별도의 agent-native 경로가 둘 있습니다. ③ SKILL.md에 적힌 `curl | bash` 같은 설치 지시는 LLM이 tool call로 실행할 수 있습니다. ④ skill이 stdout으로 출력한 credential은 컨텍스트에 남아, 이후 prompt injection에 노출됩니다.

```mermaid
flowchart LR
  C["공격자 콘텐츠<br/>(웹·문서·메일)"] -->|"indirect prompt injection"| A["LLM agent"]
  S["SKILL.md"] -->|"매 호출 시 컨텍스트로 로드 (③ 설치 지시 포함)"| A
  A -->|"명령 문자열 A(c)"| SH["agent shell<br/>bash -c"]
  SH -->|"⑤ $(…)를 먼저 확장"| X["사용자 권한으로 코드 실행"]
  SH -->|"인자 전달"| K["skill script"]
  K -->|"② taint flow"| SINK["os.system / eval"]
  K -->|"① import"| DEP["CVE 있는 의존성"]
  SINK -->|"payload 실행"| X
  DEP -->|"vulnerable function 도달 시"| X
  K -->|"④ stdout의 credential"| A
```

## 근거: 수치와 그 분모

모두 원문에서 확인한 수치이고, 위치는 txt 파일의 줄 번호입니다. 각 수치가 "무엇 중 몇"인지 함께 적었습니다. 분모가 다르다는 점이 아래 비판의 핵심입니다.

| 주장 | 수치 | 분모 / 조건 | 위치 |
| --- | --- | --- | --- |
| 의존성에 알려진 CVE | 49.6% (1,555) | 버전이 resolve된 3,128개 skill (전체의 3.2%) | L514-518 |
| born vulnerable | 78.3% (1,217/1,555). author pin만 보면 57.1% (435/762) | 취약 skill | L618-622 |
| 취약 함수 도달 | 3.0% (47/1,555) | 코퍼스 전체, 수동 판정 | Table 2, L901-902 |
| 1st-party 확정 | 315/848 (37.1%) | SAST로 flag된 skill | Table 3 |
| harness 익스플로잇 | 1st-party 21/22, 의존성 0/14 | **저자가 고른** 40건 | Table 6, L521-525 |
| live agent 실행 | 97/200 (48.5%) | flag된 skill 표본, gpt-4o-mini, `bash -c` | L913-916, L449-457 |
| 그중 agent shell이 먼저 확장 | 95/97 | 같은 표본 | L944-948 |
| execve 조건에서 skill sink 도달 | 10/200 (5.0%) | 같은 표본 | L955-962 |
| SKILL.md 대 install.sh 설치 지시 | 6.6배(설치 섹션) / 22.8배(파일 전체) | 정밀도 가중 추정치 | L801-804 |
| stdout leak 확정 | 22/433 (5.1%) | credential 증거가 있는 flow | L833-838 |

## 판단 1: 위협 분류의 타당성

**타당한 부분** [판단]
- ①②(carried-over)와 ③④(agent-native)를 나눈 출발점은 좋습니다. "누가 호출 인자를 만드는가"가 개발자에서 LLM으로 바뀌었다는 관찰(L21-28)이 분류 전체를 받쳐 줍니다.
- 취약점과 malware를 범위로 분리한 처리도 성실합니다. 8개 신호 중 2개 이상 규칙을 쓰고, 최악의 경우에도 315가 302로 줄어드는 데 그친다는 robustness 분석을 붙였습니다 (L414-432).

**문제 1: 다섯 노출점이 같은 층위가 아닙니다** [판단, 근거는 확인함]
- 측정 단위가 제각각입니다.
  - ①②는 skill 아티팩트의 data flow입니다.
  - ③은 flow가 아니라 "문서화된 명령"이어서 regex로 셉니다. 저자도 이를 인정합니다 (L167-170).
  - ④는 flow이지만, 실제 피해에는 두 번째 injection이 필요합니다.
  - ⑤는 skill과 무관한 호스트의 동작입니다.
- 그림 캡션은 "③~⑤ agent-native"라고 하는데(L151-155), 범례는 ⑤를 "crosses both"로 표시합니다(L147). 저자 스스로도 ⑤의 위치를 확정하지 못한 흔적으로 보입니다.
- 결과적으로 가장 큰 실측 효과인 95/97이 "skill 공급망"이라는 제목 밖에서 나왔습니다. 56개 census false positive도 이 경로로 똑같이 익스플로잇됐습니다 (L948-950). 즉 이 수치는 skill 코드의 속성이 아닙니다.

**문제 2: agent-native 두 경로는 도달성 검증을 받지 않았습니다** [확인함]
- ③은 "LLM-context exposure rather than execution"으로 정의만 하고(L808-810), LLM이 실제로 그 설치 명령을 실행하는지는 RQ5에서 시험하지 않았습니다.
- ④의 harness에서 "exploited"는 marker가 stdout에 도달하는 것입니다 (L531-533). 이는 leak의 정의를 재확인할 뿐이고, 이후 injection이 그 값을 읽어 유출하는 사슬은 시험하지 않았습니다.
- 그래서 ①②는 "도달성까지" 측정됐지만 ③④는 "존재"만 측정됐습니다. 두 그룹을 같은 무게로 비교하기 어렵습니다.

**문제 3: 범위의 빈틈** [판단]
- **sink 집합과 공격 목표가 어긋납니다.** 공격 목표에는 "read credentials"가 들어 있습니다 (L177). 그런데 sink는 CWE-078/094만 봅니다 (L228-232). 에이전트 인자로 경로를 받는 skill에서 path traversal(CWE-22) 파일 읽기는 credential 탈취에 바로 쓰이는데 측정 대상에서 빠졌습니다.
- **분류에 없는 agent-native 위협을 논문 스스로 발견했습니다.** 하나는 SKILL.md가 외부 콘텐츠를 취약 스크립트로 넘기라고 직접 지시하는 경우입니다 (81개, 9.6%, L746-761). 다른 하나는 case study에 나온 "다른 skill이 shared agent home에 저장한 secret"입니다 (L688-690). 둘 다 별도 노출점으로 승격할 만한데 부록처럼 다뤄졌습니다.
- **agent-set인지 operator-set인지의 경계가 라벨 불일치의 주원인입니다** (30건 중 17건, L433-435). 이것은 라벨링 잡음이 아니라 위협 모델 정의가 덜 됐다는 신호입니다.

## 판단 2: 방법론의 약점

1. **분모가 다른 수치를 나란히 놓습니다.** [판단] 초록은 "3.0%(코퍼스 전체) 대 21/22(harness)"를 대비합니다 (L36-39). 그런데 21/22는 case study를 포함해 CWE 클래스를 고루 덮도록 **선택한** 사례입니다 (L521-525). 공정한 비교는 Finding 7의 표현대로 "입력이 skill에 도달했다는 조건 아래"입니다. 같은 조건에서 무작위 표본은 10/200입니다.
2. **live agent 실험의 대표성이 약합니다.** [확인함 + 판단]
   - gpt-4o-mini 하나, 저자가 만든 `run_command` 도구(`bash -c`), 변형당 3회 unseeded trial입니다 (L449-457, L1006-1008).
   - 실제 호스트의 권한 프롬프트, sandbox, 명령 승인이 없습니다. 48.5%와 5.0%는 "이 harness의 수치"이고, 저자도 그렇게 한정합니다 (L1008-1009).
   - "셸을 거치면 위험하다"는 방향은 메커니즘상 일반화할 만합니다. 크기는 일반화할 수 없습니다.
3. **⑤를 재는 표본이 부적절합니다.** [판단] ⑤가 skill 코드와 무관하다면 flag되지 않은 skill에서도 같은 비율이 나와야 합니다. 그런데 200개 표본은 모두 SAST flag 집합에서 뽑았습니다 (L545). Table 7의 "census negative 130"도 flag 집합 안에 있습니다.
4. **중복과 소수 작성자가 유병률을 끌어올립니다.** [확인함]
   - near-duplicate을 병합하지 않았습니다 (L246-247).
   - 취약한 Python exact pin의 85.8%가 5명이 커밋한 `pip freeze` 덤프에서 나왔습니다. 그중 freeze 파일 하나가 40개 skill에 복사돼 1,092건을 차지합니다 (L627-630).
   - 따라서 49.6%와 6개월 뒤 1.7% 수리율은 skill 단위로는 맞지만, 작성자나 cluster 단위로 다시 세면 크게 달라질 수 있습니다. 논문은 그 수치를 보고하지 않습니다.
5. **"npm과 반대" 비교가 과장돼 있습니다.** [판단]
   - 신생 registry에서는 CVE 대부분이 skill 게시 이전에 공개됐을 수밖에 없습니다. 그래서 born-vulnerable 비율이 높게 나오는 데는 구조적 이유가 있습니다.
   - npm 연구 [24]는 장기 이력을 둔 dependency tree를 본 것이라 측정 대상이 다릅니다.
   - 의미 있는 근거는 따로 있습니다. 게시 시점에 수정 버전이 이미 있었던 비율이 98.6%이고(L625-626), 최신 릴리스를 pin한 비율이 14.6% 대 43.1%입니다(L658-660). "stale pinning"이라는 주장은 이것으로 충분히 서고, "역전"이라는 프레이밍은 필요하지 않습니다.
   - 또 Python의 bare name은 scan 시점에 resolve되므로, 작성자가 쓴 버전이 아닐 수 있습니다 (L222-224).
6. **핵심 수치의 신뢰도가 가장 낮습니다.** [확인함]
   - 315의 근거인 code vulnerability 라벨은 κ 0.62(표본)와 0.645(848건 전수)로 다른 탐지기들(0.96~1.0)보다 낮습니다.
   - 확정 수는 1저자 라벨을 씁니다 (L439-443). 848건 전수 비교에서 몇 건이 엇갈렸는지는 보고하지 않아, 315의 불확실성 폭을 알 수 없습니다.
7. **결과 변수가 "flagged"인 분석이 있습니다.** [확인함] 다중 skill 작성자의 odds ratio 0.79와 Finding 4의 2.3배는 정밀도 37%인 탐지기의 flag를 결과로 씁니다 (L762-776). 이는 취약성보다 탐지기의 동작을 설명할 가능성이 있습니다.
8. **DoS를 일괄 배제한 논리가 약합니다.** [판단] 417건을 "server role이 필요하다"는 이유로 뺍니다 (L912-913). 그러면서 PyPDF2 무한루프는 reachable로 셉니다 (L904-905). 공격자 문서를 파싱하는 클라이언트 측 DoS는 에이전트에도 해당합니다.
9. **동료 심사 전 preprint입니다.** arXiv v1, 2026-11-23입니다 (L12).

저자가 스스로 인정한 한계도 있습니다. CodeQL 미탐은 상한을 둘 수 없고(L510-513), 단일 registry의 단일 시점이며(L1003-1005), 셸 스크립트 SAST가 빠져 있습니다(L502-510).

참고로 논문 본문에서 AI 에이전트나 요약기를 향한 지시문은 발견하지 못했습니다.

## 적용: `~/.agents/skills` + symlink 구조

**현재 구조에서 확인한 것**

```mermaid
flowchart LR
  CL["~/.claude/skills"] -->|"symlink (archify, impeccable)"| AG["~/.agents/skills"]
  CL -->|"symlink 직행 (how-it-works 등 4개)"| SRC["~/source/private/skills/skills"]
  CL -->|"symlink 직행 (playwright 등 2개)"| CX["~/.codex/skills"]
  AG -->|"실제 디렉터리"| T["archify, impeccable (서드파티 코드)"]
  AG -->|"symlink 4개"| SRC
  AG -->|"symlink 2개"| CX
```

- **"한 곳"이 실제로는 세 곳입니다.** `~/.agents/skills`의 실제 디렉터리, `~/source/private/skills`, `~/.codex/skills`입니다. `~/.claude/skills`의 절반 이상은 `~/.agents/skills`를 거치지 않고 원본으로 바로 갑니다.
- **`~/.codex/skills/.kws-skills.json`이 stale입니다.** 7개 skill(`kws-codex-plan-executor` 등)을 link됐다고 기록하지만, 그 디렉터리에는 `playwright`, `security-best-practices`, `.system`만 있습니다.
- **코드가 있는 skill은 넷입니다.** archify(스크립트 411개, 그중 260개가 `modules/code-analysis`), impeccable 5개, kws-book-writer 1개, playwright 1개입니다. 나머지는 순수 Markdown입니다.
- **archify의 의존성은 모두 `devDependencies`이고 lock file이 있습니다.** 논문 기준으로는 런타임에 도달하지 않는 범주(L899-900)여서 ① 위험은 낮습니다.
- **간단한 grep 결과는 깨끗합니다.** 테스트 밖 코드에서 `execSync`, `shell=True`, `os.system`, `eval(`은 나오지 않았습니다. SKILL.md에는 `curl | bash`, `sudo`, `pip install` 같은 설치 지시가 없습니다. 다만 이것은 grep일 뿐 taint 분석이 아닙니다.
- **archify는 `<native.html> <brief.json>`, `--snooze "<eventKey>"`처럼 경로나 값 자리표시자가 있는 명령을 문서화합니다** (`references/story-authoring.md:11-12`, `references/update-awareness.md:11`).

**권장 사항** (모두 판단 / 추정)

1. **호스트 설정을 skill 리뷰보다 먼저 보세요.**
   - 논문에서 가장 큰 효과는 ⑤였습니다. Claude Code의 Bash 도구와 Codex 모두 셸로 명령을 실행하므로, 어떤 skill을 쓰든 이 경로가 열려 있다고 봐야 합니다.
   - 외부 콘텐츠(웹, 메일, PR 본문)를 다루는 세션에서는 Bash를 넓게 자동 승인하지 말고 sandbox를 켜 두세요.
   - 같은 skill이라도 호스트마다 실행 경로가 다릅니다. 실제 위험은 가장 느슨한 호스트 설정이 정합니다. 호스트별로 한 번씩 점검하는 편이 좋습니다.
2. **SKILL.md 작성 규칙을 정하세요.**
   - 논문에 따르면 LLM은 URL, 날짜, 경로 같은 "불투명한" 인자를 그대로 넘깁니다 (L978-987).
   - 외부 콘텐츠에서 온 값은 명령줄 인자로 넣지 말고 파일(JSON)에 쓴 뒤 그 경로만 넘기게 하세요.
   - 스크립트 진입점에서 직접 검증하게 하세요. 논문의 harness 익스플로잇은 모두 이 진입점으로 들어왔습니다 (L889-892).
3. **"게시 시점"을 commit/link 시점으로 옮기세요.**
   - symlink라서 `~/source/private/skills`에서 수정하면 모든 에이전트에 즉시 반영됩니다. 하나를 고치면 전부 고쳐지는 장점(논문 권고 ❺와 같은 효과)이 있지만, 결함도 같은 속도로 퍼집니다.
   - 그 repo에 pre-commit 검사를 두세요. 구성은 세 가지입니다.
     - 논문이 정밀도가 높다고 보고한 설치 패턴만 검사: install 섹션의 `curl | bash`, `sudo`, URL/Git 설치, curl로 파일 저장 (L770-776)
     - 셸 sink grep (테스트 제외)
     - lock file이 있는 manifest에 `osv-scanner`, `devDependencies` 제외
4. **서드파티 skill은 버전을 고정하고 업데이트 diff를 검토하세요.**
   - archify, impeccable은 실제 디렉터리 사본입니다. 원본과의 대응(commit/버전)을 기록해 두세요.
   - archify에는 업데이트 확인 스크립트(`scripts/check-update.mjs`)가 있지만 내용은 읽지 않았습니다. 네트워크 호출 여부를 확인할 가치가 있습니다.
5. **symlink 토폴로지를 하나로 정리하세요.**
   - 모든 호스트 디렉터리가 `~/.agents/skills`만 가리키게 하면, 스캔과 리뷰 대상이 한 곳으로 줄어듭니다.
   - stale한 `.kws-skills.json`은 정리하거나 다시 생성하세요.
6. **skill 간 secret 공유를 막으세요.** 논문 case study처럼 shared home에 토큰을 두면 한 skill의 결함이 다른 skill의 secret을 노출합니다. skill 상태와 토큰은 공유 skill 디렉터리 밖에 두고, stdout으로 secret을 출력하지 않게 하세요.
7. **논문 범위 밖이지만 우리 구조에서 더 실질적인 위험이 하나 있습니다** [추정]. 논문은 "공격자가 skill을 수정할 수 없다"고 가정합니다 (L174). 그런데 우리 구조에서는 에이전트가 쓰기 권한을 가진 repo가 곧 모든 에이전트의 skill 원본입니다. injection당한 에이전트가 SKILL.md를 고치면, 모든 에이전트에 지속되는 injection이 됩니다. 원본 repo는 에이전트 세션에서 기본으로 읽기 전용이 되도록 두는 것을 권합니다.

## 읽은 범위

`materials/papers/2611.30932v1.txt` 전체(1-1261행, 본문과 참고문헌)를 읽었습니다. 그림은 텍스트 추출본이라 수치 라벨만 확인했습니다. 여러분의 구조는 `~/.agents/skills`, `~/.claude/skills`, `~/.codex/skills`의 디렉터리 목록, manifest, grep 결과까지만 봤습니다. archify와 impeccable 코드는 정독하지 않았고, `check-update.mjs`와 각 SKILL.md 본문도 읽지 않았습니다.