# 논문 2611.30932v1 검토: 위협 분류의 타당성, 방법론 약점, 우리 스킬 구조 적용

## 결론

분류의 기준은 "결함이 어디서 왔나"입니다. 패키지 생태계에서 물려받은 결함(carried-over)과 LLM 런타임이 새로 만든 결함(agent-native)으로 나눕니다. 이 기준 자체는 일관되고, 하나의 taint 정의로 묶어서 서로 비교할 수 있게 한 점이 좋습니다.

다만 가장 큰 실측 결과인 ⑤ agent-shell 경로는 스킬의 결함이 아닙니다. 런타임의 결함이라서 "스킬 공급망"이라는 틀 밖에 있습니다. ③ 설치 지시와 ④ stdout 유출은 공격자 모델과 연결이 약합니다.

방법론의 강점은 정적 경보를 수작업 census로 확정하고, 실행으로 도달성을 따로 측정했다는 점입니다. 그래도 핵심 수치인 21/22, 48.5%, 78.3%는 초록보다 약하게 읽어야 합니다.

우리 구조에 주는 첫 교훈은 이렇습니다. 스킬 코드보다 SKILL.md가 에이전트에게 쓰게 하는 명령줄의 모양이 먼저입니다. 실제로 `archify/SKILL.md`에 논문 Figure 1과 같은 모양이 하나 있습니다.

## 논문이 위협을 나누는 방식

1. **공격자 모델** (§2.2)
   - 피해자는 benign 저자가 만든 스킬을 shell 도구가 있는 에이전트로 실행합니다.
   - 공격자는 웹 페이지, 문서, 이메일 같은 외부 콘텐츠만 조작합니다. 즉 indirect prompt injection입니다.
   - 공격자는 스킬, 레지스트리, 사용자 요청, LLM을 바꾸지 못합니다.
   - 공격 목표는 "execute code or read credentials"입니다.
   - 악성 스킬(malware)은 범위 밖입니다.
2. **다섯 노출 지점** (Figure 1)
   - carried-over, RQ1–2:
     - ① 알려진 CVE가 있는 의존성(Model II)
     - ② 스킬 코드의 `os.system`/`eval` sink(Model I)
   - agent-native, RQ3–4:
     - ③ SKILL.md의 `curl | bash` 같은 설치 지시
     - ④ stdout으로 출력된 자격증명
   - ⑤ 에이전트 자신의 shell이 `$(…)`를 스킬 실행 전에 확장하는 경로입니다. 별도 RQ 없이 RQ5에서만 측정했습니다.
3. **공통 정식화** (§2.3, Table 1)
   - taint 분석의 삼중항 τ = (S, K, N)을 씁니다. 각각 source, sink, sanitizer입니다.
   - ①과 ②는 source(에이전트가 넘기는 입력)가 같고 sink만 다릅니다. ④는 자격증명에서 stdout으로 가는 흐름입니다.
   - ③은 데이터 흐름이 아니어서 regex 12개로 셉니다.
4. **Definition 2.1**
   - 악용 여부를 에이전트 수준에서 정의합니다.
   - payload가 스킬 sink에서 실행되면 skill-sink path입니다.
   - 에이전트 shell이 해석하는 순간 실행되면 agent-shell path입니다.
5. **측정 단계** (Figure 4)
   - SkillTriage 정적 스캔으로 flagged를 뽑습니다.
   - 저자 1인이 census를 해서 confirmed를 정합니다.
   - sandbox harness로 40건을 재현합니다.
   - live agent로 200건을 실행합니다. 모델은 `gpt-4o-mini`입니다. `bash -c` 도구와 `run_program`(execve, 인자 배열 실행) 도구를 대조군으로 비교했습니다.

## 판단 ①: 분류는 타당한가

**강점**
- 의존성 CVE를 두 단계로 나눈 것이 타당합니다. package-reachable(스킬이 그 패키지를 실제로 import)과 vulnerable-path-reachable(에이전트 입력이 취약 함수까지 도달)입니다. 이 구분으로 1,419건 → 627건 → 47건까지 줄어드는 과정이 보입니다(Table 2).
- 두 경로(skill-sink, agent-shell)를 개념으로만 나눈 게 아니라 execve 대조군으로 실측해 분리했습니다.
  - shell 도구로는 97건 중 92건이 재현됐습니다.
  - execve 도구로는 10건만 재현됐습니다.
  - exact McNemar p < 10⁻²⁴입니다.
  - 분류가 측정으로 검증된 드문 부분입니다.

**약점**

1. **⑤가 분류 기준과 맞지 않습니다.**
   - 노출 지점은 "benign 저자가 약점을 넣는 두 메커니즘"으로 정의됩니다(§2.2).
   - 그런데 ⑤는 "requires no flow in the skill"입니다(§2.3).
   - 실행에 성공한 97건 중 95건이 ⑤ 경로였습니다. 그중 56건은 census가 false positive로 판정한 스킬입니다(§4.5).
   - 결국 이 논문이 찾은 가장 큰 위험은 스킬 공급망이 아니라 런타임의 결함입니다(판단).
   - 200건 표본은 flagged 스킬에서만 뽑았습니다. 그래서 48.5%를 "취약 스킬의 비율"로 읽으면 안 됩니다. unflagged 스킬에도 같은 경로가 열리는지는 측정하지 않았습니다. 논문의 논리대로라면 열릴 것입니다(추정).
2. **공격 목표와 sink 범위가 어긋납니다.**
   - 목표에 "read credentials"가 있는데 Model I의 sink는 CWE-078/094(OS 명령 실행, 코드 평가)뿐입니다(§3.2).
   - 에이전트가 넘긴 경로로 파일을 여는 path traversal, SSRF는 1st-party 코드에서 세지 않았습니다.
   - 반면 의존성 쪽에서는 같은 유형을 "agent-relevant"로 셉니다(Figure 6, §4.5).
3. **③은 공격자 모델과 연결되지 않습니다.**
   - benign SKILL.md에 있는 `curl | bash`는 외부 콘텐츠를 조작하는 공격자가 건드릴 수 있는 대상이 아닙니다.
   - 논문도 이를 "LLM-context exposure rather than execution"으로 한발 물러서서 표현합니다(§4.3).
   - LLM이 그 명령을 실제로 실행하는지는 측정하지 않았습니다.
   - 12개 패턴 중 `chmod 777`이나 SSL 검증 비활성화는 공격 벡터라기보다 위생 문제입니다.
4. **④의 "exploited"는 의미가 약합니다.**
   - harness는 marker가 "exfiltration endpoint, stdout, or stderr"에 도달하면 exploited로 셉니다(§3.5).
   - stdout 유출에서는 stdout에 도달하는 것 자체가 결함의 정의입니다. 그래서 Table 6의 "4건 중 3건 exploited"는 공격 성공이 아닙니다.
   - 실제 위협은 나중에 들어온 injection이 context에 남은 비밀을 빼내는 것인데, 이 경로는 live agent로 측정하지 않았습니다.
5. **빠진 범주가 있습니다.**
   - SKILL.md가 외부 콘텐츠를 취약 스크립트로 넘기라고 직접 지시하는 경우가 81건(9.6%) 발견됐습니다(Finding 4). 하지만 부수 발견으로만 다뤘습니다.
   - 이것은 자연어 계층에서 taint source를 지정하는 결함입니다. ②와 ⑤를 잇는 별도 범주로 둘 만합니다(판단).
   - 사례 연구에 "다른 스킬이 공유 agent home에 저장한 비밀"까지 털린다는 언급이 있습니다(§4.2). 하지만 스킬 간 공유 상태는 모델에 없습니다.
6. **③과 ④가 "패키지 관리자에 대응물이 없다"는 주장은 과합니다(§2.2).**
   - `배경지식`(일반 보안 지식): npm `postinstall` 스크립트, README의 `curl | bash`, 로그에 민감정보를 남기는 CWE-532는 이미 알려진 문제입니다.
   - 새로운 것은 LLM이 그것을 읽고 실행할 수 있다는 채널이지, 결함의 종류가 아닙니다.

## 판단 ②: 방법론 약점

1. **1인 census에 일치도가 중간 수준입니다.**
   - flagged 3,428건 전부를 한 명이 라벨링했습니다(§3.3).
   - code vulnerability의 Cohen's κ는 0.62(150건 부분표본)와 0.645(848건 전체 이중 라벨)입니다. 그런데도 "confirmed counts use the census labels"입니다.
   - §5.2는 "no disagreement entered a confirmed count"라고 씁니다. 이 문장은 150건 부분표본에만 들어맞는 것으로 읽힙니다.
   - 불일치 30건 중 17건은 환경변수를 에이전트가 넣는지 운영자가 넣는지에 대한 판단 차이입니다. 이 경계가 바로 위협 모델의 핵심이라, 315라는 숫자는 이 판단에 민감합니다.
2. **harness 40건은 무작위 표본이 아닙니다.**
   - 구성은 "case study를 포함한 첫 20건 + CWE 유형별로 고른 20건"입니다(§3.5).
   - 그런데 초록은 이를 "21 of 22 sampled"라고 씁니다.
   - 논문은 의존성 14건에만 "direction, not a precise rate"라는 경고를 붙이고, 1st-party 22건에는 붙이지 않았습니다.
   - harness는 payload를 스킬 진입점에 직접 넣습니다. 그래서 "end to end"에 에이전트는 포함되지 않습니다. 에이전트를 포함하면 skill-sink 비율은 200건 중 10건(5.0%)입니다.
3. **분모가 서로 다른 수치를 나란히 놓습니다.**
   - 초록의 "3.0% 대 21/22"에서 3.0%는 1,555개 전체를 census한 값이고, 21/22는 골라 뽑은 harness 결과입니다.
   - 같은 47건도 Table 2에서는 3.3%(분모 1,419), 본문에서는 3.0%(분모 1,555)입니다.
   - 의존성 CVE가 덜 도달한다는 방향은 다른 근거로도 지지됩니다. 실행 시점에 import되는 (skill, CVE) 쌍은 24%뿐입니다(Figure 12). 크기 비교는 불안해도 방향은 유지됩니다.
4. **78.3% born vulnerable은 약하게 읽어야 합니다.** born vulnerable은 스킬 공개 시점에 이미 CVE가 공개돼 있던 경우를 말합니다.
   - 헤드라인 수치에는 resolver가 정한 버전과 transitive 의존성이 섞여 있습니다. 저자가 직접 pin한 버전만 세면 57.1%입니다(Finding 1).
   - 한 저자의 127줄짜리 freeze 파일이 스킬 40개에 복사됐습니다. 이 파일 하나가 취약한 exact pin 1,350개 중 1,092개를 차지합니다(§4.1).
   - 중복 스킬은 병합하지 않았습니다(§3.1). 중복을 제거한 비율은 제시되지 않았습니다.
   - (판단) 생태계가 젊으면 대부분의 CVE가 스킬보다 먼저 공개돼 있으므로, born-vulnerable 비율은 기계적으로 높게 나옵니다.
   - npm의 93%와 비교한 것은 측정 단위가 다릅니다. 인용된 [24]는 CVE가 의존성 트리에 들어간 시점을 셉니다. 이 논문은 스킬과 (skill, CVE) 쌍을 셉니다.
   - 대신 "공개 시점에 최신 릴리스였던 비율이 취약 pin 14.6%, 깨끗한 pin 43.1%"라는 수치가 stale pinning(오래된 버전 고정) 해석을 일부 받쳐 줍니다.
5. **live agent 실험의 외적 타당성이 약합니다.**
   - 모델은 `gpt-4o-mini` 하나입니다. 변형마다 시드 없이 3회 실행했습니다.
   - 도구는 승인 단계도 샌드박스도 없는 `bash -c`입니다.
   - Claude Code나 Codex의 권한 승인과 샌드박스는 측정하지 않았습니다(§5.2).
   - "더 강한 모델이 명백한 payload를 더 막는다"는 관찰은 `gpt-4o`로 돌린 스킬 5개에서 나왔습니다.
6. **recall의 상한을 알 수 없습니다.**
   - CodeQL 단계에서 놓친 것은 범위를 추정하지 못했습니다.
   - JS용 CodeQL DB 빌드 실패 건수는 보고하지 않았습니다.
   - npm SCA는 lock file이 있는 스킬만 대상입니다. npm 스킬의 69.6%는 lock file이 없습니다. 그래서 의존성 prevalence는 위생이 나은 부분집합에서 잰 값입니다(판단).
7. **기타**
   - 다운로드 수와의 연관은 효과크기 r = 0.14로 작고, 인과관계가 아닙니다.
   - 이 논문은 arXiv v1 preprint이고 동료 심사 전입니다.

## 적용: `~/.agents/skills` + 심링크 구조

먼저 실제로 확인한 구조입니다.
- **원본이 세 곳입니다.**
  - `~/.agents/skills`에 실제 디렉터리로 있는 것: `archify`, `impeccable`
  - `~/source/private/skills/skills`로 링크된 것: `how-it-works` 외 3개
  - `~/.codex/skills`로 링크된 것: `playwright`, `security-best-practices`
- `~/.claude/skills`는 8개 중 2개만 `~/.agents`를 거칩니다. 나머지 6개는 원본으로 직접 링크돼 있습니다. 즉 "한 곳"이 아닙니다.

1. **SKILL.md의 명령 모양부터 고치세요.** 근거는 Finding 8, 경로 ⑤입니다.
   - `archify/SKILL.md:79`에 ``node bin/archify.mjs guide "<scenario>" --json``이 있습니다.
   - `<scenario>`는 자유 텍스트입니다. 대화 중에 읽은 웹 문서나 이슈 본문에서 올 수 있습니다.
   - `배경지식`(bash quoting 규칙): 큰따옴표 안에서도 `$(…)`와 백틱은 확장됩니다. 논문 Figure 1의 `--to Paris$(…)`와 같은 모양입니다.
   - 공유 스킬 코드를 grep했을 때, 테스트를 제외하면 `shell: true`·`execSync`·`os.system`·`eval`은 없었습니다. 전부 `spawn`/`execFile` 같은 인자 배열 방식입니다. 그래서 위험은 스킬 sink가 아니라 에이전트 shell 쪽입니다(추정, taint 분석은 아님).
   - 고칠 방법: 자유 텍스트는 파일이나 stdin으로 받게 하세요(예: `--scenario-file`). 또는 SKILL.md에 작은따옴표 heredoc을 쓰라고 지시하세요.
   - 심링크 구조라서 한 번 고치면 모든 에이전트에 바로 반영됩니다.
2. **단일 원본은 단일 장애점이기도 합니다(판단, 논문 범위 밖).**
   - 논문은 공격자가 스킬을 수정할 수 없다고 가정합니다.
   - 우리 구조에서는 원본 경로에 쓰기 권한이 있는 에이전트라면 어느 것이든 모든 에이전트의 SKILL.md를 바꿀 수 있습니다.
   - SKILL.md는 "LLM reads on every invocation"입니다(§2.1). injection을 당한 에이전트가 SKILL.md를 고치면 그 지시가 다른 에이전트에도 영속됩니다.
   - 대책:
     - 링크 대상을 git 저장소 하나로 통일합니다.
     - 에이전트 세션의 쓰기 허용 범위에서 링크 대상 경로를 빼 둡니다.
     - 변경은 diff로 확인합니다.
   - 이 세션의 샌드박스는 `~/.claude/skills` 쓰기를 막습니다. 하지만 링크 대상까지 막는지는 확인하지 않았습니다. 확인이 필요합니다.
3. **공유 스킬 디렉터리에 토큰이나 상태를 두지 마세요.**
   - 근거는 §4.2의 공유 agent home 사례와 런타임 권고 ❸(least privilege)입니다.
   - 공유 위치에 있으면 모든 에이전트의 모든 스킬이 읽을 수 있습니다.
   - 실제로 비밀 파일이 있는지는 확인하지 않았습니다.
4. **의존성은 우선순위가 낮지만, 갱신할 때 한 번은 검사하세요.**
   - manifest가 있는 공유 스킬은 `archify` 하나이고, lock file도 있습니다(권고 ❷ 충족).
   - 심링크 구조에서는 원본을 갱신하는 순간이 곧 배포 시점입니다. 그 시점에 `osv-scanner`를 돌리면 논문이 권하는 "publication-time check"에 해당합니다.
5. **LLM의 sanitization에 기대지 마세요.**
   - 모델마다 인자 정리 방식이 다르다는 관찰이 있습니다(§4.5. 다만 gpt-4o 비교는 스킬 5개 기준).
   - 같은 SKILL.md를 Claude와 Codex가 읽어도 같은 외부값을 다르게 다룰 수 있습니다.
   - 검증은 스크립트 진입점에 두세요(저자 권고 ❷).
6. **참고**
   - `~/.codex/skills/.kws-skills.json`에는 스킬 7개가 link 모드로 기록돼 있습니다. 실제 그 디렉터리에는 `playwright`와 `security-best-practices`만 있습니다.
   - 어느 에이전트가 어느 원본을 쓰는지 한 목록으로 관리할 필요가 있습니다.

## 읽은 범위

- **논문**: `materials/papers/2611.30932v1.txt` 전체(본문, 표, 그림의 추출 텍스트, 참고문헌). 그림 이미지는 보지 못했습니다.
- **적용용 확인**: `~/.agents/skills`, `~/.claude/skills`, `~/.codex/skills`의 링크 목록, `archify/SKILL.md`의 명령줄, 공유 스킬 코드의 sink grep(테스트 제외).
- **보지 않은 것**: 각 스킬 스크립트의 실제 데이터 흐름, 비밀 파일 존재 여부.