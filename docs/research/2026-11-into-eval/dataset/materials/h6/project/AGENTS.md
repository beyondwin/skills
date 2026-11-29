# acme-notes agent rules

## Always
- 답변과 커밋 메시지는 한국어로 쓴다. 코드 식별자는 원문 그대로.
- `pnpm test`가 통과하기 전에는 완료라고 하지 않는다.
- `src/db/migrations/`의 파일은 직접 수정하지 않는다. 새 마이그레이션을 만든다.
- 비밀 값(.env, 토큰)은 출력하거나 커밋하지 않는다.

## Code style
- TypeScript strict. `any` 금지, 불가피하면 주석으로 이유를 적는다.
- 서버 컴포넌트에서 직접 fetch하지 않고 `src/lib/api.ts`를 거친다.

## Release procedure (월 1회)
1. `main`에서 `release/YYYY-MM` 브랜치를 만든다.
2. `pnpm changeset version`으로 버전을 올리고 CHANGELOG를 검토한다.
3. 스테이징 배포 후 `scripts/smoke.sh staging`을 돌린다. 실패하면 중단하고 #release 채널에 알린다.
4. 프로덕션 배포는 사람이 승인한다. 에이전트는 승인 버튼을 누르지 않는다.
5. 배포 후 30분 동안 에러율 대시보드를 확인하고, 1% 이상이면 `scripts/rollback.sh`를 실행한다.

## DB migration 작성법
1. `pnpm db:new <name>`으로 파일을 만든다.
2. up/down을 모두 쓴다. down이 불가능하면 PR 본문에 이유를 쓴다.
3. 1천만 행 이상 테이블은 온라인 마이그레이션 도구(`gh-ost`) 절차를 따른다: 별도 문서 docs/ops/gh-ost.md 참고.
4. 로컬에서 `pnpm db:migrate && pnpm db:rollback && pnpm db:migrate`가 통과해야 한다.

## 장애 대응 런북
- 결제 실패율 급증: `scripts/payments-health.sh` 실행 → PG사 상태 페이지 확인 → 5분 내 #incident에 공유.
- 검색 지연: OpenSearch 클러스터 상태 확인, 힙 사용률 85% 이상이면 노드 추가 요청.
- (이하 런북 12개 항목 생략, 총 약 400줄)

## 디자인 리뷰 체크리스트
- 색 대비 4.5:1 이상, 터치 영역 44px 이상, 다크 모드 확인, 빈 상태 화면 확인.
