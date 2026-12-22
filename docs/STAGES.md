# 階段說明

每段按同一格式說明。原有 0.2 與 1.2 不納入本版運行；0.1 問卷樣本供欄位及量表核對。

正式配對仍從2.1.2的四份合併Excel開始。下列選用命令可獨立準備上游輸入，不切換正式入口或資料。

## 選用原始資料準備

在含有 `mappings/` 的 Study 2 原始碼目錄，使用同一套 Python 環境執行：

```sh
python -m study2 prepare-raw-intake --manifest /private/path/intake.json \
  --raw-dir /private/path/1.1_raw_file --output-dir /private/path/new-workbooks
```

輸出目錄的上層必須存在。每次準備指定全新目錄；輸入驗證、轉換或工作簿驗證失敗時，既有輸出維持原狀。成功時一次交付 A/B/C/D 四份工作簿，以及只供本機保存的 `raw-intake-receipt.json`。收據記錄輸入釘選、各來源筆數、分流數及輸出雜湊。工作簿沿用原欄位和順序，來源仍以 `Survey` 標籤表示。

清單是本機 JSON。頂層只包含 `format`、`mappings` 和 `sources`。`format` 填 `study2_raw_intake_v1`。`mappings` 以以下三個檔名為鍵，值為原始碼檔案的 64 位小寫 SHA-256。`sources` 的每項包含 `source_id`、`file`、`sha256`、`role`、`wave`、`mapping` 和 `sheet`。`file` 填 `--raw-dir` 下的檔名，`sha256` 填整個檔案的 SHA-256。

未來批次如選用已核對的 Social Work Dream 欄位，改用 `study2_raw_intake_future_swd_v1`，並在頂層釘選 `school_dictionary`。可用 `--preview` 取代 `--output-dir`，核對整批輸入而不寫出工作簿。欄位、字典、停止條件及移交流程見[操作指南](#future-raw-intake-operator-runbook)。

- `2.1.1_produce_ABCD.py`
- `1.3.1_standardise_paperform_data.py`
- `1.3.2_standardise_separate_school_data.py`

以下 `{role}` 逐一填 `student` 和 `parent`。每個來源欄位必須與表中對應，合共 20 項及 18 份檔案。

| `source_id` | `file` | `mapping` | `wave` | `sheet` |
| --- | --- | --- | --- | --- |
| `legacy_{role}` | 已選定的 `{role}_panel_responses_<數字>.xlsx` | `legacy_system` | `survey` | `0` |
| `qualtrics_{role}_{t0,t1}` | 已選定的 `Study 2 Student Survey T0` 等四個角色及輪次的 `.csv` | `qualtrics` | `T0` 或 `T1` | `null` |
| `paper_{role}_{original,log2}` | `HKU_2026_Student_final.xlsx`、`HKU_2026_Student_final_log2.xlsx` 及 Parent 對應檔案 | `paperform` | `flag` | `0` |
| `swd_{role}_{original,log2}` | `HKU_2026_Student (Social Work Dream).xlsx`、`HKU_2026_Student (Social Work Dream)_log2.xlsx` 及 Parent 對應檔案 | `socialworkdream` | `unassigned` | `0` |
| `school_{caritas,tungwah}_{role}` | `(T0)明愛馬鞍山中學.xlsx`、`(T0)東華三院李潤田紀念中學.xlsx`，每份各列兩項，檔名及雜湊一致 | `school_question` | `T0` | `student_sheet` 或 `parent_sheet` |
| `school_loksin_{role}` | `樂善堂劉德student.xlsx` 或 `樂善堂劉德parent.xlsx` | `school_direct` | `T0` | `0` |

Qualtrics 按第三列的 `ImportId` 讀欄位。只保留 `Finished` 為 `true` 且 `Progress` 為 100 的回應。`ResponseId` 隨答案保留。角色檢查使用對應題目欄位。同一角色的 T0/T1 有機會共用 `ImportId`，因此清單的輪次必須來自原匯出的來源證據。檔名中的日期、相同欄位或更新時間都不能證明輪次或來源。

Every supported role/wave/layout requires its complete consumed ImportId inventory, including identity, school, contact, date and scale fields. Blank response cells remain valid missing answers; an absent or renamed required column stops preparation. Unknown question ImportIds also require schema review. Revised T0 profiles require all four time items and all fourteen frequency items, although these new blocks are retained only in the pinned source and are not scored by the existing analysis.

紙本的正本和 log2 按次序合併。一般紙本依原規則將 `complete_T0_(Y/N)` 為 `Y` 分至 T1，其餘留在 T0。Social Work Dream 保持未分輪，分別附加到 A 和 B。紙本和學校的建立日期沿用既有批次日期。舊系統的建立和更新時間保留原值。Qualtrics 沿用原本 America/Denver 至 UTC 的轉換規則。相同內容的列保留原有重數，交既有 merged adapter 判斷。

Normal-paper markers are checked as literal worksheet cells before routing: trimmed, case-insensitive `Y` retains historical T1; `N` and blank retain historical T0. Blank-marker counts are reported in the receipt. Other markers, including `Yes`, `T1`, numeric values, literal NA-like tokens, Excel errors and formulas, stop the batch with a source-slot and row-count diagnostic for review. Formula results and pandas missing-value coercion cannot authorize a wave. This guard does not reinterpret historical rows or split SWD into waves.

換入正式資料前，須獨立核對已登記的合併列、重數、身分及版本，並解決任何未登記的問卷選項。收到的合併檔和原始問卷數量相符，只能證明已核對的回應成員，不能代替逐欄及其他來源核對。

### Future raw intake operator runbook

#### Pin the batch

Work from the candidate source tree. Keep the manifest, dictionary, preview and prepared workbooks in private local storage. Use the full snapshot expected by the existing [2.1.2 workflow](#212-合併來源).

Start with the [raw manifest source and mapping tables](#選用原始資料準備). Pin each of the 20 logical slots explicitly, including both sheets of each shared workbook, the four dated Qualtrics exports with verified role and wave, and the three mapping-script SHA-256 values. Set `format` to `study2_raw_intake_future_swd_v1`. Add the top-level `school_dictionary` object with `file` set to the reviewed dictionary workbook's basename and `sha256` set to its lowercase SHA-256. Keep the workbook next to the manifest. Use the separately approved 12-alias candidate or a separately reviewed successor. The dictionary needs a single sheet with the current 2.1.3 lookup columns.

| SWD slot | Collector | Respondent school | Merged route |
|---|---|---|---|
| Student original and log2 | C `SCHOOL1` | H `student_demographics_01` | A, `socialworkdream_student` |
| Parent original | C `SCHOOL(X)` | D `SCHOOL` | B, `socialworkdream_parent` |
| Parent log2 | C, first `SCHOOL` | D, second `SCHOOL` | B, `socialworkdream_parent` |

Column C must identify Social Work Dream on every populated row. Both log2 columns participate in the raw sparsity filter. D supplies the respondent school, including blank D cells. The workbooks retain respondent-school values, and the receipt separately records paper-form mode, collector and dictionary outcomes. The supported SWD layouts require the approved header inventory and multiplicities, including administrative columns. Missing, renamed or additional columns can change sparsity and stop preparation even when a file has a valid pin. Known unused administrative duplicates on separate-school sheets are accepted only at the documented slot and column positions. Inspect the source layout with its owner if a new field or layout is reported.

#### Revised T0 Qualtrics forms (candidate)

The optional `study2_raw_intake_qualtrics_t0_v2` format adds the pinned `qualtrics_student_t0_new` and `qualtrics_parent_t0_new` slots to the same inventory. They are additive: keep both original T0 slots. The ordinary T1 slots should pin the current full exports. Pin the previously accepted student T1 raw export under `historical_student_t1` (file basename and SHA-256, read from `_archive`). This is a continuity input, not another survey to merge. Use only the archive tied to the prior accepted household exception evidence.

The archive checksum is not exception authority. For this format, supply the existing independently accepted private replay handoff and its separately recorded digest via `--historical-approval` and `--historical-approval-sha256`. Do not derive either from the intake manifest or manufacture a new handoff. The loader authenticates the handoff's original manifest/evidence, requires the exact approved archive and mapping bytes, reconciles the seven approved response identities, and checks each current complete row against its archived version before retaining code 5. Additional responses receive the separately approved code 6. Missing authority, changed versions, a changed archive or an expanded exception set stops preparation. The independent digest is recorded in the receipt; identifiers remain private.

```sh
python -m study2 prepare-raw-intake --manifest /private/batch/intake.json \
  --raw-dir /private/batch/1.1_raw_file --preview \
  --historical-approval /private/approved/handoff.json \
  --historical-approval-sha256 "$APPROVED_HANDOFF_SHA256"
```

Use that same independently approved authority for preparation after preview. These flags do not load an installed configuration, activate a runtime, or grant approval to the current batch. The legacy and future-SWD formats accept no historical exception flags.

New T0 requires recorded consent as well as Qualtrics Finished and 100% progress. A clear class/grade label supplies the grade number; unparseable labels stay blank. The two current revised forms keep the actual school answer and never infer it from the embedded distribution label. Pupil numbers and new device/online behaviour items remain in the pinned raw exports, not in the existing analytical projection. New student `親戚` is distinct from `其他`; keep the earlier approved student T1 coding only on unchanged archived rows. None of these rules turns intake preview into native admission, matching, scoring or dashboard validation.

#### Preview once, then prepare

```sh
python -m study2 prepare-raw-intake --manifest /private/batch/intake.json \
  --raw-dir /private/batch/1.1_raw_file --preview
```

Compare the preview with the source receipts. Check input counts, A/B/C/D counts, the SWD column roles, and the mapped, unmapped, missing and dictionary-delete counts. Unmapped and blank schools require review in the existing workflow. Dictionary counts use the retained school cell values during preparation. The downstream workbook reader may interpret literal tokens such as `NA` as missing during native admission. Stop for a missing or changed pin, inconsistent collector, ambiguous layout, unknown questionnaire choice or unexpected count. Resolve confirmed source or policy issues and update the manifest on evidence. The student household-choice policy must be approved before an unknown option can be prepared.

After accepting the preview, run the same command with `--output-dir /private/batch/prepared` in place of `--preview`. Choose a new directory whose parent exists. Keep the four workbooks and receipt together. After a disconnect, check for a complete set and verify its receipt and workbook hashes before attempting another preparation.

#### Hand off through the existing merged workflow

Before an authorized switch, reconcile the prepared files against the accepted dated A/B/C/D input set. Apply date changes only through existing approved transition evidence. A date-only transition cannot authorize an edit to a registered school or other answer field. Confirm exact source keys, permanent IDs, versions and full-row multiplicity with the native registry, and resolve every rejected existing occurrence. Check that the approved processed corrections, review decisions, exclusion layers and version-bound controls still apply to the proposed inventory. Preview covers pinned input preparation and aggregate dictionary interpretation. Native admission and analytical continuity require their own evidence.

The operator uses the current private update guide and existing 2.1.2 manifest, validation and coordinated activation process once the input, registry and control checks pass and the switch is authorized. Record the previous accepted input pins and recovery point before switching. If activation or post-switch checks fail, follow the existing [recovery procedure](PORTABLE_WORKFLOW.md#recovery) to restore the authorized prior input and control binding, and verify the retained or restored publication. A preparation command has no effect on those bindings.

## 1.1 登記及匯入原始資料

- **目的：** 保留所有原始提交與來源版本，避免重複下載增加提交。
- **輸入：** 目前接入四份2.1.2合併Excel、完整ready清單及固定欄位；1.1不另外匯入。
- **輸出：** submissions、submission_versions、run_records；來源副本。
- **一行：** 一份原始提交；同一提交可以有多個內容版本。
- **規則：** 目前合併檔缺少永久提交ID：所有來源首次登記原始行及完整內容，重排用內容對應；原內容修改／刪除而身份無法確認時停止。原始来源的Qualtrics／舊系統ID機制保留但本版不直接讀入。
- **執行：** `study2 manifest`、`study2 validate --step 1.1 --manifest …`、`study2 run --manifest …`。
- **人工工作：** 核實來源 namespace，登記新來源或欄位；不可猜測碰撞身份。
- **常見錯誤：** 來源缺失、未知欄位、不是完整快照、已登記內容無法對應的修改／刪除。
- **驗收：** 相同輸入或重排不增加提交；來源消失／鍵變更不得靜默發布。

## 1.3 紙本標準化

- **目的：** 對齊一般紙本、Social Work Dream 和三所學校資料。
- **輸入：** 原流程的紙本／學校來源；目前新程式只接收其在2.1.2的已標準化結果。
- **輸出：** 統一答案欄位、原始行登記、批次日期與日期可信度。
- **一行：** 一份紙本登錄提交，不代表已核實的獨立孩子。
- **規則：** 原程式已把FQOL0–4轉為1–5；新版本不再加1。按2026-10-06決定，使用目前建立時間判90日，保留批次日期來源，不證明實際日期。
- **執行：** `study2 validate --step 1.3 --manifest …`；正式使用完整 run。
- **人工工作：** 核實日期或修正標準化答案；無法對應的原行修改須停止。
- **常見錯誤：** 數字電話多出小數位、多個電話被拼接、日期只有批次可信度。
- **驗收：** 原值可追查；重排不換 ID；批次日期按已接受政策判資格，但日期來源與實際年齡缺失須保留。

## 2.1.1 網上資料標準化

- **目的：** 對齊舊系統不同問卷版本及現行 Qualtrics。
- **輸入：** 原流程的網上匯出；目前只接收其在2.1.2的已標準化結果，不重新讀四份CSV。
- **輸出：** 統一答案、來源原輪次、完成狀態及原始觀察時間。
- **一行：** 一份網上提交；未完成或未知問卷也保存。
- **規則：** 原網上轉換使用既有欄位映射及完成資格；目前合併檔已是標準化答案，直接接入，不重新转碼或推定不存在的ResponseId。
- **執行：** `study2 validate --step 2.1.1 --manifest …`。
- **人工工作：** 核實新選項或問卷版本；不可默認未知選項為零。
- **常見錯誤：** ResponseId 缺失、未知選項、建立時間缺失或鍵碰撞。
- **驗收：** 完成與未完成數可核對；相同 ResponseId 的更新保存新版本。

## 2.1.2 合併來源

- **目的：** 把紙本及網上提交置於同一資料模型。
- **輸入：** A_T0-student_merged.xlsx、B_T0-parent_merged.xlsx、C_T1-student_merged.xlsx、D_T1-parent_merged.xlsx。
- **輸出：** 同批次的完整記錄集合及來源位置。
- **一行：** 一份提交；此階段尚未去重或推定孩子身份。
- **規則：** 不以答案相似或電話相同直接刪除；整行完全相同、原始來源及標準化答案也相同的額外副本列為exact_input_repeat，保留全部原始行及代表ID。
- **執行：** `study2 validate --step 2.1.2 --manifest …`。
- **人工工作：** 調查來源缺失或意外縮減。
- **常見錯誤：** 增量匯出被誤當完整快照。
- **驗收：** 每個來源貢獻及總提交數核對；全部排除仍留在原始資料庫。

## 2.1.3 校名、年級及答案檢查

- **目的：** 使用共同校名字典，整理年級及有效題目編碼。
- **輸入：** 合併提交、本機版本化字典。
- **輸出：** 校名／學校特徵、未知校名清單、資格與答案問題標記。
- **一行：** 同一份提交，新增清理值及狀態。
- **規則：** MAP 用正式校名；DELETE 排除而不刪原始提交；不猜測不清楚年級。缺失或非法題目保持缺失。
- **年級格式：** 共用解析器支援F.1／S.1／P.4、Form 1、G3／G5A、Year 1、小學三年級、中文班別及全形字元。整理為學段內1–6，明示學段供提示使用；G／Year本身不推定學段。原值保留在grade_raw。升班描述、年級範圍、7–12或無法解讀文字不猜測轉碼，也不憑班號／學號補年級。
- **既有證據：** 如舊程式把同一原始格式清為缺失，只接受可重現的新舊年級解析結果作相容證據，包括日後讀取或回退至舊資料版本；其他孩子身份欄位仍須完全一致，不改寫原始來源、人工裁定及首次永久登記。
- **執行：** 完整 run 後 `study2 validate --step 2.1.3`。
- **人工工作：** schools 審核表填 MAP／DELETE、原因及審核者。
- **常見錯誤：** 字典 key 衝突、校名未知、題目超出編碼、答案過少。
- **驗收：** 字典改動可追查；主流學校與其他／未知學校另列。

## 2.1.4 確認孩子身份及親子指向

- **目的：** 確認提交是否屬於同一孩子；家長回應以所指孩子分組。
- **輸入：** 合資格提交、可用的人工身份決定。
- **輸出：** 穩定 child_id、確認／待審／拒絕候選及決定事件。
- **一行：** 身份成員表是一份提交指向一個暫定或確認的孩子群組；候選表是一對提交或一個待審提交。
- **規則：** 完整生日、性別相同，另須同校精確聯絡、同校電話恰差一位、或轉校但精確聯絡。合併設定啟用 `allow_contact_bridge_components` 及 `allow_contact_subgroups` 時，逐個聯絡連通子群檢查身份完整一致、沒有有效人工不配對或失效決定，即自動確認，保留成員及直接連結證據；不得切開既有人工／已確認身份。子群之間缺少連結及孤立提交留待核實，不自動判為不同孩子；資料不足或矛盾交既有更正流程。另判成人，不把孩子連結當作成人連結。問卷奇偶不作條件。
- **欄位分工：** 年級及班號／學號不作身份門檻；保留原值及年級／時間提示。相隔少於30日亦不要求相同班號；確認身份後才進入2.1.5處理重填。
- **執行：** 完整 run；`study2 validate --step 2.1.4`；review-export／review-import。
- **人工工作：** 核實未達自動門檻的電話錯誤、共享電話、雙胞胎、多候選人、成人證據不足及漏配。
- **常見錯誤：** 身份證據不足、舊人工決定遇到新矛盾、互相矛盾的 LINK／UNLINK。
- **驗收：** 已知 NONMATCH 不得自動確認；來源版本改變後不繞過重新審核。

## 2.1.5 T0、短期重填及 T1

- **目的：** 在確認孩子身份後，按每個孩子／填卷類別選輪次。
- **輸入：** 身份群組、目前建立時間或人工核實時間、資格狀態；批次建立時間已获接受。
- **輸出：** T0／T1 選擇、重填指向、未滿 90 日及其他 follow-up 狀態。
- **一行：** 同一份提交的分析選擇，不是刪除紀錄。
- **規則：** 學生固定最早合資格T0，最新且至少90日後的合資格回應為T1。`student_anchored_hk_nearest_v2`先保留學生T1香港日期同日或之後的家長回應作T1候選，選最新；剩餘回應按與學生T0實際時間的絕對差距選最近一份作T0，可早於學生且不設日數上限，等距須核實。沒有學生T1時所有可靠日期的家長回應可作T0候選；沒有學生基線則另列。保留原標籤、帶方向的日期差及未選原因。家長自身不再要求90日，30日重填只在同輪且同一成人內處理，保護最近基線。
- **執行：** 完整 run；`study2 validate --step 2.1.5`。
- **人工工作：** 處理缺失或並列日期。紙本目前建立時間已獲接受用於90日，但仍保留批次標記。
- **常見錯誤：** 連續重填把基線推後、日期缺失、來源日期異常。
- **驗收：** 29／30／89／90 日及三份以上案例符合指定結果。

## 2.1.6 持續人工修正

- **目的：** 沿用核實決定、救回誤排除、拆分及補上身份連結。
- **輸入：** 最新版本審核包、來源版本、審核者及理由。
- **輸出：** 追加式 decisions、supersedes 關係、套用／重新待審事件；新完整運行。
- **一行：** 一項受控人工決定。
- **規則：** 有效決定優先；失效ID／版本衝突整包拒絕；身份證據變更重新待審；LINK_ADULT獨立處理同一成人，不能改孩子身份。本版不按舊重編號自動遷移。
- **執行：** review-export、review-import，然後建立清單重跑。
- **人工工作：** 詳見操作指南的 action 表；核實集標籤與操作分開。
- **常見錯誤：** 編輯識別欄、沒有理由、矛盾三角連結、對舊版本修改。
- **驗收：** 無效包不部分寫入；重跑保留有效決定；孩子及成人決定分開；現有舊修正须由研究同事對應新穩定ID核實。

## 3.1.1 A–D 及 AC／BD

- **目的：** 輸出每輪學生／家長回應和跨期樣本。
- **輸入：** 最終輪次選擇。
- **輸出：** A=T0學生、B=T0家長回應、C=T1學生、D=T1家長回應；AC／BD 寬表。
- **一行：** A–D 是一份選定回應；AC是同一孩子兩輪學生回應；BD是同一孩子、同一成人的兩輪家長回應。
- **規則：** 每個孩子／類別／家庭輪次最多一份。BD以選定基線家長為錨，選學生T1時段內該成人的最新合資格回應，不設家長自身90日門檻，可與D／F使用的家長回應不同。原標籤、理由、成人證據、日期差及ID另列。家長T1可在沒有家長T0時獨立選出，但不進BD／EF。
- **執行：** run 產生版本化 Excel；validate --step 3.1.1。
- **人工工作：** 檢查數量變動和待審個案，不在發布 Excel 直接改數據。
- **常見錯誤：** 混用不同 RUN 檔案、把 BD 稱作已確認同一位家長。
- **驗收：** AC=C；BD≤同一孩子家長回應跨期數，BD不要求D全部為同一成人。dashboard、資料庫和Excel數量一致，BD專用tall視圖為每組两行。

## 3.1.2 每輪親子樣本 E／F

- **目的：** 連結同一孩子的學生與家長回應。
- **輸入：** 每個孩子的選定 A–D。
- **輸出：** E=T0親子、F=T1親子，另列 student_only／parent_only。
- **一行：** 同一孩子在指定輪次的一份學生及一份家長回應。
- **規則：** 須指向同一child_id，再按學生香港曆日分輪，不設額外固定日數上限。日期差及可信度保留，不聲稱同時觀察。
- **執行：** 完整 run；validate --step 3.1.2。
- **人工工作：** 身份歧義須在 review 包解决，不選第一個家長。
- **常見錯誤：** 共享電話錯配兄弟姊妹；把確認身份誤當同時填卷。
- **驗收：** 每輪每孩子只有一個親子組合；未解決連結不形成配對。

## 3.1.3 修正親子及 EF

- **目的：** 輸出已套用修正的 E／F，連結跨期親子樣本。
- **輸入：** E／F 及有效人工決定。
- **輸出：** E／F final、EF final、填卷人資料變更標記及描述統計資料。
- **一行：** EF 是同一孩子的兩輪學生與家長回應，共四份選定提交。
- **規則：** 以孩子連結；不能只因家長 ID 相同合併。成人出生年份及任一精確聯絡另判一致性，關係只作參考；成人身份未知不阻止已確認同孩子的EF，但不能進BD。
- **執行：** 完整 run；validate --step 3.1.3。
- **人工工作：** 核實照顧者變更；不能推定前後都是同一填卷人。
- **常見錯誤：** 跨孩子 EF、誤把家長年齡欄當關係欄。
- **驗收：** EF 的四份回應都屬同一孩子；E／F／EF 與分析 cohort 標記一致。

## 發布與描述統計

- **目的：** 讓 Excel 和 dashboard 引用同一已檢查版本。
- **輸入：** 完整運行、核實標籤、計分及檔案／備份檢查。
- **輸出：** 不可變 RUN 資料夾、目前版本指標、還原備份、品質及描述統計頁。
- **一行：** analysis.parquet是家庭視圖的一份選定回應；parent_longitudinal.parquet是BD的一份選定成人回應；統計表是一個篩選樣本的一項指標。
- **規則：** 共用計分層只算一次；完整題目才出正式分數；每項顯示有效 N、分母及缺失；主流學校分析另列其他與未知。
- **執行：** publish／rollback／dashboard／watch。
- **人工工作：** 研究團隊核實案例集與版本可比性；報告明確引用 RUN。
- **常見錯誤：** 更新失敗、資料過期／匯出時間未知、缺題當作零、拿候選數當人數。
- **驗收：** 失敗保留舊版；指標可恢復；備份可還原；核實覆蓋與未能判定比例可查。
