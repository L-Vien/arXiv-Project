# Hướng dẫn gán nhãn thủ công M3

Tài liệu này hướng dẫn một member chạy từ bước chọn publication đến khi có
file nhãn cuối cùng. Mỗi member chỉ cần thay `MEMBER_ID`; nếu dữ liệu M1/M2
được tổ chức khác cấu trúc chuẩn, chỉ cần sửa các biến đường dẫn tương ứng,
không cần sửa code Python.

## 1. Chuẩn bị

Chạy các lệnh từ thư mục gốc repository:

```bash
cd /path/to/arXiv-Project

# Chỉ thay giá trị này.
MEMBER_ID=24127023

# Các đường dẫn này có thể giữ nguyên nếu dùng layout chuẩn.
M1_ROOT=/path/to/data/m1
M2_ROOT=/path/to/data/m2
M3_ROOT=/path/to/data/m3-${MEMBER_ID}
PAPER_IDS_DIR="$PWD/input/member-paper-ids"
```

Range của member được lấy tự động từ `input/member_ranges.csv`:

```bash
RANGE_ID=$(awk -F, -v id="$MEMBER_ID" \
  '$1 == id { print $3; exit }' input/member_ranges.csv)

if [ -z "$RANGE_ID" ]; then
  echo "Không tìm thấy MEMBER_ID trong input/member_ranges.csv: $MEMBER_ID" >&2
  exit 1
fi

PAPER_IDS="$PAPER_IDS_DIR/$MEMBER_ID.txt"
BIBTEX="$M2_ROOT/$RANGE_ID/bibtex.jsonl"
REFERENCES="$M1_ROOT/$RANGE_ID"

test -f "$PAPER_IDS" || { echo "Thiếu file paper IDs: $PAPER_IDS" >&2; exit 1; }
test -f "$BIBTEX" || { echo "Thiếu file BibTeX: $BIBTEX" >&2; exit 1; }
test -d "$REFERENCES" || { echo "Thiếu thư mục references: $REFERENCES" >&2; exit 1; }

mkdir -p "$M3_ROOT/input-validation" \
  "$M3_ROOT/selection" \
  "$M3_ROOT/labeling/$RANGE_ID"

echo "member=$MEMBER_ID range=$RANGE_ID"
echo "bibtex=$BIBTEX"
echo "references=$REFERENCES"
```

### Layout dữ liệu khác nhau

`selection` không yêu cầu M1 và M2 phải nằm cùng một thư mục. Nếu member có
layout khác, giữ nguyên `MEMBER_ID` và gán trực tiếp hai biến sau:

```bash
BIBTEX=/duong-dan/thuc-te/toi/bibtex.jsonl
REFERENCES=/duong-dan/thuc-te/toi/thu-muc-chua-references.json
```

`BIBTEX` phải là một file `bibtex.jsonl`. Với lệnh `selection`,
`REFERENCES` phải là một thư mục chứa (trực tiếp hoặc lồng bên dưới) các file
`references.json`; chương trình sẽ tìm các file này đệ quy. Nếu member chỉ có
một file `references.json`, hãy đặt `REFERENCES` là thư mục cha của file đó.

## 2. Kiểm tra đầu vào M3

Nên chạy validation trước khi chọn publication:

```bash
python -m src.matching.validation \
  --bibtex "$BIBTEX" \
  --references "$REFERENCES" \
  --paper-ids "$PAPER_IDS" \
  --output "$M3_ROOT/input-validation/$RANGE_ID.json"
```

Mở file report và chỉ tiếp tục khi có:

```json
"status": "passed",
"error_count": 0
```

Cảnh báo M2 được giữ lại trong report nhưng không phải lỗi đầu vào M3. Nếu có
error, dừng lại và sửa đường dẫn hoặc dữ liệu trước khi gán nhãn.

## 3. Chọn publication để gán nhãn

```bash
python -m src.matching.selection \
  --bibtex "$BIBTEX" \
  --references "$REFERENCES" \
  --paper-ids "$PAPER_IDS" \
  --member-id "$MEMBER_ID" \
  --range-id "$RANGE_ID" \
  --output-dir "$M3_ROOT/selection/$RANGE_ID"
```

Kết quả gồm:

```text
$M3_ROOT/selection/<range-id>/data_inventory.csv
$M3_ROOT/selection/<range-id>/manual_publication_assignment_<member-id>.csv
$M3_ROOT/selection/<range-id>/manual_publication_shortlist.csv
```

Assignment có 6 publication:

- 3 publication `train`;
- 1 publication `valid`;
- 1 publication `test`;
- 1 publication `spare`.

`estimated_matchable_entries` là số BibTeX entry có tín hiệu arXiv ID, DOI
hoặc title giống một reference arXiv của cùng paper. Đây chỉ là tín hiệu sàng
lọc, không phải số cặp match thật và không được tính vào chỉ tiêu gán nhãn.
Danh sách shortlist gồm tối đa 50 paper đủ điều kiện để thay nếu một paper
chính thức sau review không đạt 20 match. Công cụ ưu tiên paper có ít BibTeX
entry hơn trong nhóm có ít nhất 30 cặp *ước lượng*; nếu không đủ ứng viên, nó
nới bộ lọc theo tier và ghi tier vào assignment.

Không tự thay đổi `arxiv_id` trong assignment. Nếu phải thay publication,
lấy một paper chưa dùng từ shortlist, ghi lại paper cũ và mới, giữ đúng
3 train / 1 valid / 1 test cho mỗi member, rồi tạo template và review lại.
Paper đã từng gán nhãn thủ công, kể cả paper bị thay, không được đưa vào pool
gán nhãn tự động.

## 4. Tạo template nhãn

```bash
ASSIGNMENT="$M3_ROOT/selection/$RANGE_ID/manual_publication_assignment_${MEMBER_ID}.csv"
LABEL_ROOT="$M3_ROOT/labeling/$RANGE_ID"

python -m src.matching.labeling prepare \
  --assignment "$ASSIGNMENT" \
  --bibtex "$BIBTEX" \
  --references "$REFERENCES" \
  --output "$LABEL_ROOT/labels_template.csv"

python -m src.matching.labeling prepare-review \
  --input "$LABEL_ROOT/labels_template.csv" \
  --output-dir "$LABEL_ROOT/review"
```

`prepare-review` tạo file tổng hợp:

```text
$LABEL_ROOT/review/labels_review.csv
```

Các dòng không có candidate arXiv được điền trước là `no_match`. Không xóa
dòng BibTeX nào khỏi template.

## 5. Gán nhãn bằng giao diện

Nếu chưa cài Streamlit:

```bash
python -m pip install "streamlit>=1.40,<2"
```

Khởi chạy giao diện:

```bash
streamlit run src/matching/labeling_app.py -- \
  --input "$LABEL_ROOT/review/labels_review.csv" \
  --output "$LABEL_ROOT/review/labels_completed.csv"
```

Mỗi dòng tương ứng với một BibTeX entry. Chỉ dùng các trạng thái:

Giao diện hiển thị metadata của BibTeX (DOI, URL, venue/journal) ở cột trái và
metadata của từng candidate (DOI, URL, venue, submission date) ở cột phải.

Khi đổi publication hoặc bộ lọc, giao diện tự mở entry đầu tiên còn `status`
trống. Nếu publication đã được gán nhãn hết, giao diện mở entry đầu tiên để
review lại.

- `match`: chọn đúng một `groundtruth_arxiv_id`;
- `no_match`: không có reference arXiv phù hợp, để ground truth rỗng;
- `uncertain`: chỉ dùng tạm trong lúc review, không được giữ trong file final.

Khi cross-review, reviewer nhập `Reviewer ID` một lần ở sidebar, chọn bộ lọc
`Review = Pending review`, kiểm tra nhãn hiện tại rồi bấm `✓ Đã review`. ID
reviewer được lưu ngay vào dòng hiện tại và phải khác `annotator`. Chỉ các nhãn
`match` hoặc `no_match` mới có thể được xác nhận đã review. Nếu nhãn được sửa
sau khi xác nhận, reviewer cũ sẽ bị xóa và dòng đó phải được review lại.

Không nhập candidate giả, không dùng `None`, `null` hoặc chuỗi rỗng làm ID
reference. Nếu title BibTeX thiếu, dùng author/year/DOI và thông tin reference
để quyết định; không tự đoán title.

## 6. Validate nhãn cuối

Sau khi hoàn tất review:

```bash
python -m src.matching.labeling validate \
  --input "$LABEL_ROOT/review/labels_completed.csv" \
  --template "$LABEL_ROOT/labels_template.csv" \
  --output "$LABEL_ROOT/labels_final.csv" \
  --final
```

Chỉ dùng `labels_final.csv` cho các bước matching, feature engineering và
đánh giá. Nếu lệnh báo lỗi, không sửa trực tiếp file final để bỏ qua lỗi; hãy
sửa file review rồi chạy validate lại.
Trong chế độ `--final`, mỗi paper `train`/`valid`/`test` phải có ít nhất 20
entry `match` có ground truth hợp lệ. `no_match` vẫn được giữ để bao phủ toàn
bộ BibTeX entry nhưng không tính vào mốc 20; paper `spare` chưa được đưa vào
split chính thức nên chỉ được cảnh báo. `official_split` còn kiểm tra năm paper
và ít nhất 100 match cho từng member. Nếu paper không đủ match thật, thay paper
theo shortlist và review, không tự đổi `no_match` thành `match`.

### Ghép nhãn của năm thành viên

Khi cả năm member đã có `labels_final.csv` hợp lệ, chạy một lần từ thư mục gốc.
`SELECTION_ROOT` và `LABELING_ROOT` trỏ tới bộ dữ liệu được dùng cho kết quả:

```bash
DATA_ROOT="${M3_DATA_ROOT:-../data}"
SELECTION_ROOT="$DATA_ROOT/m3/selection"
LABELING_ROOT="$DATA_ROOT/m3/labeling-new"
python -m src.matching.assemble_manual \
  --data-root "$DATA_ROOT" \
  --selection-root "$SELECTION_ROOT" \
  --labeling-root "$LABELING_ROOT"
```

Lệnh kiểm tra đủ 5 paper chính thức và 1 spare mỗi member, đúng 3/1/1,
ít nhất 20 match thật mỗi paper chính thức và 100 mỗi member, cùng độ phủ
BibTeX entry theo M2. Nếu thành công, nó ghi manifest chung,
`labels_manual_modeling.csv`, `labels_manual_all.csv` (có spare),
`spare_manifest.csv` và `assembly_report.json` vào `$DATA_ROOT/m3/`.

## 6.1 Dry-run trước khi sinh feature

Sau khi đã có `partition_manifest.csv` và
`labels_manual_modeling.csv`, kiểm tra nhanh số record M2/M1 và candidate pair
trước khi chạy feature engineering:

```bash
python -m src.matching.pipeline dry-run \
  --data-root "$DATA_ROOT" \
  --partition-manifest "$DATA_ROOT/m3/manifests/partition_manifest.csv" \
  --labels "$DATA_ROOT/m3/labels/manual/labels_manual_modeling.csv" \
  --json-output "$DATA_ROOT/m3/validation-reports/dry-run.json"
```

Dry-run chỉ đọc dữ liệu, không sinh feature và không thay đổi nhãn. Báo cáo
hiển thị số publication, BibTeX record, reference có `ref_arxiv_id`, candidate
pair và phân bố `match`/`no_match` theo từng range.

## 6.2 Sinh feature cho M3

Sau khi dry-run hợp lệ, sinh 26 feature không chứa nhãn bằng lệnh:

```bash
python -m src.matching.pipeline build-features \
  --data-root "$DATA_ROOT" \
  --partition-manifest "$DATA_ROOT/m3/manifests/partition_manifest.csv" \
  --output-dir "$DATA_ROOT/m3/features" \
  --json-output "$DATA_ROOT/m3/validation-reports/feature-build.json"
```

Pipeline luôn fit TF-IDF một lần trên toàn bộ publication `train`, sau đó
dùng cùng vectorizer cho `train`, `valid` và `test`. Mỗi dòng JSONL có
`feature_schema_version`, khóa candidate và đúng 26 giá trị trong `values`;
không ghi `status` hay `groundtruth_arxiv_id`. Có thể giới hạn output bằng cách
lặp `--range-id range-01`, nhưng việc fit vẫn dùng toàn bộ train để giữ schema
đặc trưng nhất quán giữa các range.

## 6.3 Chọn ngưỡng cho heuristic gán nhãn tự động

Sau khi feature đã được ghi vào M3, không cần dán lại đoạn Python dài. Module
baseline tự đọc manifest, `labels_manual_modeling.csv` và các feature JSONL theo
layout chuẩn. Từ thư mục gốc repository, chạy rule-based baseline:

```bash
python -m src.matching.baseline --data-root "$DATA_ROOT" --model-type rule_based
```

Rule-based baseline không train model; nó tính điểm từ các feature theo
`RuleWeights`, chọn threshold trên manual `valid`, đánh giá manual `test`, rồi ghi:

```text
$DATA_ROOT/m3/models/baseline_rule_based.joblib
$DATA_ROOT/m3/evaluation-reports/baseline_rule_based.json
```

Chỉ dùng `baseline_rule_based.json` để lấy ngưỡng cho automatic labeling.
Không chạy Logistic Regression hoặc Random Forest để tạo nhãn tự động; hai
mô hình này được huấn luyện sau khi ghép split chính thức ở mục 6.5. Không dùng
manual `test` để chọn ngưỡng.

## 6.4 Automatic labeling pool

Sau khi cố định rule-based threshold trên manual valid, chạy từ thư mục gốc:

```bash
DATA_ROOT="${M3_DATA_ROOT:-../data}"
AUTO_LABEL_THRESHOLD=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["threshold"])' "$DATA_ROOT/m3/evaluation-reports/baseline_rule_based.json")
python -m src.matching.auto_label --data-root "$DATA_ROOT" --threshold "$AUTO_LABEL_THRESHOLD"
```

`AUTO_LABEL_THRESHOLD` lấy trực tiếp từ baseline report trên **manual valid**.
Auto label tính cùng rule score từ title, author (gồm first-author match), year
và DOI trên M1/M2; nó không tải hoặc suy luận bằng model `.joblib`.
Ngưỡng được chọn là **0.43**. Lệnh đọc
`input/member-paper-ids`, M2 BibTeX và M1 references; loại các publication
manual trong split chính thức và các
publication có `labels_final.csv` trong thư mục labeling chung.
Nó chọn ngẫu nhiên có seed 42 nhưng tái lập được ít nhất 10% publication còn
chưa gán nhãn thủ công của mỗi member, gán toàn bộ BibTeX entries và ghi vào
`data/m3/labels/automatic/` ba file: `labels_automatic.csv`,
`partition_manifest_automatic.csv`, `auto_label_report.json`. Mỗi member có
1 publication automatic valid, 1 test, còn lại train. Không trộn nhãn automatic
với file manual; manifest automatic là phần bổ sung cho split chính thức.
Paper được chọn mà luật không match entry nào vẫn thuộc 10% paper gán nhãn tự
động; thầy không đặt mức match tối thiểu cho từng paper loại này. Report ghi
`publications_without_matches` cho toàn nhóm và từng member. Nhóm giữ cách
chọn mẫu ngẫu nhiên để có cả trường hợp `no_match` trong đánh giá riêng.

Cleaning policy `2.0` được dùng chung với feature generation: title/venue giữ
Unicode và toán tử toán học; author được chuẩn hóa thành họ + initials; DOI
được canonicalize; năm lấy từ publication year tường minh. Report ghi cả
`cleaning_policy_version` và `feature_schema_version`.

Để thử nhanh với hai publication mỗi member và output tạm:

```bash
python -m src.matching.auto_label \
  --data-root "$DATA_ROOT" \
  --threshold "$AUTO_LABEL_THRESHOLD" \
  --max-publications-per-member 2 \
  --output-dir /tmp/m3-auto-label-smoke
```

Bản thử sẽ có `coverage_met=false`; không dùng nó cho submission. Nhãn
automatic là pseudo-label từ heuristic title/author/year/DOI nên cần báo cáo
riêng chất lượng và không dùng làm bằng chứng độc lập về độ chính xác model.

## 6.5 Ghép split manual và automatic

```bash
python -m src.matching.official_split --data-root "$DATA_ROOT"
```

Lệnh kiểm tra không trùng publication/citation, đúng nguồn nhãn và mỗi member
có đúng một publication manual và một publication automatic trong từng tập
`valid`/`test`. Ba file gộp được ghi vào `data/m3/official/`:
`partition_manifest.csv`, `labels_modeling.csv` và `split_report.json`.
Các file manual và automatic gốc được giữ riêng để truy xuất nguồn.

Feature cho split chính thức phải được tạo vào thư mục khác với bộ manual thử:

```bash
python -m src.matching.pipeline build-features \
  --data-root "$DATA_ROOT" \
  --partition-manifest "$DATA_ROOT/m3/official/partition_manifest.csv" \
  --output-dir "$DATA_ROOT/m3/official/features" \
  --json-output "$DATA_ROOT/m3/official/feature_report.json"
```

Khi feature chính thức đã hoàn tất, chạy baseline và train hai mô hình bằng:

```bash
python -m src.matching.official_model --data-root "$DATA_ROOT" --model-type rule_based
python -m src.matching.official_model --data-root "$DATA_ROOT" --model-type logistic_regression
python -m src.matching.official_model --data-root "$DATA_ROOT" --model-type random_forest
```

Vì có hàng triệu candidate pairs, bước train giữ mỗi positive và negative khó
nhất của từng BibTeX entry, được xác định bằng rule score; toàn bộ candidate
vẫn được dùng khi xếp hạng valid/test. Threshold được chọn bằng manual valid.
Báo cáo gồm MRR@5 chỉ trên entry có ground-truth match (`mrr_queries` là mẫu số)
và no-match F1 riêng cho manual/automatic và tổng hợp. Entry đã review là
`no_match` tạo hàng candidate toàn negative và vẫn có dòng prediction,
nhưng không tính vào chỉ tiêu nhãn thủ công hay tập Q của MRR. Nếu một tập
không có match, MRR là `null`.
Không sử dụng điểm automatic test để chọn mô hình cuối.
Tiêu chí chọn model và tie-break chỉ dùng valid được ghi tại
[`docs/m3_model_selection.md`](../../docs/m3_model_selection.md).

Sau khi chọn mô hình bằng valid, xuất một dòng prediction cho mỗi BibTeX
entry của các publication trong split chính thức (bao gồm entry không có
candidate hoặc không có ground truth). Đây là phương án A thầy chấp nhận;
entry `no_match` có `groundtruth_arxiv_id = null` trong Parquet và không vào
mẫu số MRR@5:

```bash
python -m src.matching.official_predictions \
  --data-root "$DATA_ROOT" \
  --model "$DATA_ROOT/m3/official/models-v2/logistic_regression.joblib"
```

Output mặc định gồm `data/m3/official/predictions.csv` và
`data/m3/official/predictions/part-00000.parquet` theo schema M3. Có thể đổi
đường dẫn bằng `--output` và `--parquet-output`. Cả hai chứa các cột
`arxiv_id`, `partition`, `citation_key`, `groundtruth_arxiv_id`, `cand_1` đến
`cand_5`.

## 6.6 Đóng gói sáu bảng Parquet

Xuất `papers`, `references` cho toàn bộ 25.000 publication được giao từ M1
corpus; `elements`, `hierarchy`, `bibtex` từ M2 chính thức cho cùng phạm vi;
và `predictions` từ M3 chỉ cho các publication thuộc tập matching chính thức
(2.520 publication trong bộ dữ liệu M3):

`official_dataset` tạo sáu bảng nguồn; `official_group_dataset` tạo gói chung;
`official_package` chia theo năm member và kiểm định từng gói. Lệnh đóng gói
dừng nếu bất kỳ member nào không đạt. Kiểm tra nội dung trước khi đăng công
khai lên Hugging Face và gửi link qua Moodle.

### Xuất predictions và đóng gói bộ dữ liệu

Sau khi ba model report đã có và đã chốt Logistic Regression theo quy tắc
valid trong [`docs/m3_model_selection.md`](../../docs/m3_model_selection.md),
chạy từ gốc repository. Các thư mục `source_tables`, `group_dataset-final` và
`member_datasets-final` cần chưa tồn tại. Mỗi lệnh phụ thuộc vào output của
lệnh trước.

```bash
DATA_ROOT="${M3_DATA_ROOT:-../data}"
./.venv/bin/python -m src.matching.official_predictions \
  --data-root "$DATA_ROOT" \
  --model "$DATA_ROOT/m3/official/models-v2/logistic_regression.joblib"
./.venv/bin/python -m src.matching.official_dataset \
  --data-root "$DATA_ROOT" \
  --output-root "$DATA_ROOT/m3/official/source_tables"
./.venv/bin/python -m src.matching.official_group_dataset \
  --data-root "$DATA_ROOT" \
  --source-root "$DATA_ROOT/m3/official/source_tables" \
  --output-root "$DATA_ROOT/m3/official/group_dataset-final"
./.venv/bin/python -m src.matching.official_package \
  --data-root "$DATA_ROOT" \
  --input-root "$DATA_ROOT/m3/official/group_dataset-final/data" \
  --output-root "$DATA_ROOT/m3/official/member_datasets-final"
```

Lệnh đầu phải in `predictions: 115223` và `publications: 2520`. Xem
`$DATA_ROOT/m3/official/source_tables/source_report.json` để ghi số dòng
thực tế của sáu bảng; chỉ sau khi cả năm
`member_datasets-final/<member_id>/member_dataset_validation.json` có
`passed: true` mới chuyển gói cho từng thành viên. `group_dataset-final/`
là gói chung có data card và sáu config; mỗi `member_datasets-final/<id>/`
chỉ chứa paper thuộc range của thành viên đó. Khi tải lên Hub bằng `hf upload`,
dùng `--type dataset --no-private` để repo công khai theo yêu cầu môn học;
đăng nhập riêng trên máy của từng thành viên và không đưa token vào lệnh hay
repository. Tên repo và chủ sở hữu do nhóm chọn trước khi upload.

Gói chung có `README.md` và sáu thư mục Parquet dưới `data/`. Mỗi gói thành
viên có `README.md`, `build_summary.json`,
`member_dataset_validation.json` và sáu thư mục Parquet ở gốc. Ví dụ lệnh
đăng gói hoàn chỉnh (thay `HF_OWNER` bằng tài khoản hoặc organization có
quyền ghi):

```bash
./.venv/bin/hf auth login
./.venv/bin/hf upload "$HF_OWNER/arxiv-m3-group" \
  "$DATA_ROOT/m3/official/group_dataset-final" . \
  --type dataset --no-private --delete "*.parquet"
MEMBER_ID=24127023  # thay bằng ID thành viên đang upload
./.venv/bin/hf upload "$HF_OWNER/arxiv-m3-$MEMBER_ID" \
  "$DATA_ROOT/m3/official/member_datasets-final/$MEMBER_ID" . \
  --type dataset --no-private --delete "*.parquet"
```

Gói chung chỉ cần một người có quyền trên tài khoản/organization nhóm đăng.
Mỗi thành viên nhận đúng thư mục `member_datasets-final/<id>/`, đăng bằng tài
khoản của mình và kiểm tra repo công khai cùng sáu config trước khi gửi link.
`--delete "*.parquet"` đồng bộ các shard Parquet trên repo với gói được đăng,
tránh giữ file không còn nằm trong sáu thư mục dữ liệu.

## 7. Nguồn dữ liệu của bước `selection`

Các chỉ số BibTeX trong inventory được đọc trực tiếp từ file truyền qua
`--bibtex` trong lệnh trên. Với layout chuẩn, đó là:

```text
$M2_ROOT/<range-id>/bibtex.jsonl
```

`selection` chỉ đọc file BibTeX được truyền qua `--bibtex`; inventory được
tính từ chính file đó.

Trong `bibtex.jsonl`, code dùng các trường:

- `arxiv_id` để lọc theo `$PAPER_IDS`;
- `title`, `authors`, `year` để tính tỷ lệ thiếu metadata;
- mỗi dòng để đếm `bibtex_count`.
- tín hiệu arXiv ID, DOI, title của từng BibTeX entry để ước lượng số entry
  có thể match với reference arXiv cùng paper.

Candidate/reference statistics được đọc riêng từ `REFERENCES` của M1:

- tổng số reference;
- số `ref_arxiv_id` duy nhất;
- số reference arXiv bị trùng.

`selection` không lấy các chỉ số này từ `statistics.json`,
`validation_report.json`, `bibtex_provenance.jsonl` hoặc kết quả M3 cũ. Vì vậy,
để chắc chắn dùng M2 mới nhất, hãy kiểm tra biến `BIBTEX` trước khi chạy:

```bash
realpath "$BIBTEX"
head -n 1 "$BIBTEX"
```

## 8. Output cần bàn giao

Member gửi lại tối thiểu các file sau:

```text
input-validation/<range-id>.json
selection/<range-id>/data_inventory.csv
selection/<range-id>/manual_publication_assignment_<member-id>.csv
selection/<range-id>/manual_publication_shortlist.csv
labeling/<range-id>/labels_template.csv
labeling/<range-id>/labels_final.csv
```

Giữ nguyên `MEMBER_ID`, `RANGE_ID`, assignment và template để nhóm có thể truy
vết chính xác dữ liệu đã dùng cho M3.
