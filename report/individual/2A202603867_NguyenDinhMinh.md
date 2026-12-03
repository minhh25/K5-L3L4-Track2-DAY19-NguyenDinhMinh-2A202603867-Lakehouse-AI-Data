# Báo cáo cá nhân — Lab 19: Lakehouse và quản lý dữ liệu AI có phiên bản

## 1. Thông tin

- Họ và tên: Nguyễn Đình Minh.
- MSSV: 2A202603867.
- Lớp: K5 · L3/L4 · Track2.
- Repo bài nộp: https://github.com/minhh25/K5-L3L4-Track2-DAY19-NguyenDinhMinh-2A202603867-Lakehouse-AI-Data
- Ngày thực hiện: 03/12/2026, múi giờ Việt Nam.
- Phiên bản kiểm tra: working tree trên commit nền `928a42e5b4e957af73319e24a3b80dc112491c88`; chưa tạo commit bài làm hoặc push. Đối chiếu SHA-256 của code trong `../../lab/results/audit-provenance.json`.
- Môi trường: Python 3.11.4; macOS/Darwin 27.0.0, arm64; NumPy 2.0.2; pytest 8.4.2; môi trường riêng `.venv`.

## 2. Tóm tắt cách làm

Bài làm nằm trong [template.py](../../lab/src/template.py), dùng engine được cấp để tạo các bảng độc lập cho từng drill. Helper `_load_chunks` đọc corpus JSON và tính `chunk_hash` bằng hàm SHA-256 của engine. Giữ nguyên engine, raw-data, test và manifest FROZEN.

M1 ghi run manifest rồi đọc lại file để lấy snapshot lịch sử. M2 đối chiếu reader theo đường dẫn với writer qua catalog. M3 quan sát trạng thái dòng và file qua ba giai đoạn delete, expire, cleanup. M4 dùng tập khóa `(chunk_hash, model_id, dimension)` để tái sử dụng embedding và giữ vector cũ. M5 ghi riêng dữ liệu theo bưu cục để quan sát pruning. S1 nâng format v2 lên v3 và kiểm tra sidecar xóa.

Mỗi lượt sinh bằng chứng dùng warehouse tạm mới; warehouse được dọn sau khi kết thúc. Manifest M1 được sao chép nguyên byte vào results. `observations.json` trỏ tới bản manifest lưu trong repo, thay cho đường dẫn warehouse tạm đã hết hiệu lực. Không đưa toàn bộ warehouse vào bài nộp.

## 3. Kết quả và bằng chứng

Các số dưới đây lấy từ lượt chạy thật, chi tiết trong [observations.json](../../lab/results/observations.json). Log pytest giữ nguyên stdout/stderr của subprocess; chỉ tiếp tục sinh bằng chứng nếu từng lệnh trả exit code 0.

| Phần kiểm tra | Kết quả | Bằng chứng |
|---|---|---|
| FROZEN | 17/17 file khớp | [frozen.txt](../../lab/results/frozen.txt) |
| Smoke | Exit code 0, chạy hết M1–M5 và S1 | [smoke.txt](../../lab/results/smoke.txt) |
| Core | 8 passed, 2 deselected | [pytest-core.txt](../../lab/results/pytest-core.txt) |
| Biên và FROZEN | 20 passed | [pytest-edge.txt](../../lab/results/pytest-edge.txt) |
| Stretch | 2 passed, 8 deselected | [pytest-stretch.txt](../../lab/results/pytest-stretch.txt) |
| Toàn bộ suite | 35 passed | [pytest-all.txt](../../lab/results/pytest-all.txt) |
| Audit chức năng bổ sung | 6 trường hợp đạt | [audit-functional.txt](../../lab/results/audit-functional.txt) |

Các lượt kiểm tra có phần test trùng nhau; không cộng các hàng thành số test độc lập. Suite đầy đủ gồm 8 core, 2 stretch, 7 edge, 13 FROZEN và 5 content-scope = 35 test. `deselected` là test bị loại bởi bộ lọc marker.

### M1 — Time Travel và Run Manifest

Hoàn thiện `build_run_manifest` với đủ 7 trường: run_id, table, snapshot_id, model_id, dimension, prompt_version, index_version; snapshot và dimension được chuyển thành số nguyên.

Nạp corpus v1 tạo snapshot `1001`, ghi [run_manifest.json](../../lab/results/run_manifest.json), cập nhật v2 tạo snapshot `1002`. Sau khi đọc lại manifest từ đĩa, đọc snapshot `1001` lấy được chính sách COD `1.5%`; latest có `2.0%`. Có 8 hash lịch sử. Current snapshot sau time travel vẫn là `1002`, `read_did_not_rollback=True`.

Mục đích là truy lại đầu vào của một lượt chạy AI khi dữ liệu đã thay đổi. Bài học: đọc snapshot cũ không đổi trạng thái hiện tại; rollback cần thao tác ghi riêng. Manifest ghim dữ liệu và cấu hình, không tự lưu trữ toàn bộ dữ liệu và không bảo đảm tái sinh nguyên văn câu trả lời LLM.

### M2 — Direct Path và Catalog

Reader được tạo từ `table.metadata_path`, đọc 8 dòng. Thử gọi `write_rows` thực tế gây `PermissionError`; chỉ bắt đúng exception này. Sau đó load lại bảng qua catalog, append một chunk có hash, latest có 9 dòng và snapshot tăng.

Kết quả: `direct_read_count=8`, `direct_write_blocked=True`, `catalog_count_after_write=9`, `catalog_snapshot_advanced=True`.

Mục đích là hiểu vai trò quản lý con trỏ metadata và commit của catalog. Engine dùng kiểm phiên bản CAS, khóa writer cục bộ và thay catalog bằng `os.replace`. Tính chỉ đọc là contract của DirectPathTableReader trong bài. Đây chưa phải kiểm chứng catalog phân tán trên cloud.

### M3 — Delete-But-Still-There

Nạp 8 chunks v1, rồi append riêng `CHUNK-RECALL-01` để có file vật lý riêng. Quan sát bằng đọc bảng và `Path.exists()`, không gán sẵn kết quả.

| Thời điểm | Latest chứa chunk thu hồi | Snapshot trước delete còn đọc được qua metadata hiện hành | File thu hồi còn |
|---|---|---|---|
| Sau logical delete | Không | Có, chứa chunk thu hồi | Có |
| Sau expire, trước cleanup | Không | Không; đọc gây KeyError | Có |
| Sau orphan cleanup | Không | Không | Không |

`removed_orphan_files` có 1 file data bị xóa. Tên file chứa UUID nên thay đổi giữa các lượt chạy; tên cụ thể của lượt sinh observations chỉ có giá trị lịch sử.

Mục đích là phân biệt ẩn dòng, hết hạn snapshot và xóa file. File được ghi riêng để sau khi hết tham chiếu có thể xóa toàn bộ. Nếu file còn chứa dòng hợp lệ và vẫn được snapshot sống tham chiếu, cleanup không thể xóa cả file. Kết quả chỉ xác nhận phạm vi warehouse mô phỏng, không chứng minh xóa ở backup hay hệ thống ngoài bài.

### M4 — Hash-Keyed Incremental Re-Embed

`reembed_incremental` sao chép danh sách embedding cũ, tạo set khóa tổng hợp và chỉ gọi embedder khi khóa chưa có. Mỗi khóa mới được thêm ngay vào set để loại trùng trong cùng batch. Nếu chunk thiếu hash, tính từ text. Không sửa danh sách hay các bản ghi đầu vào.

| Lượt | Embed calls mới | Tổng hàng embedding |
|---|---:|---:|
| v1, 64d | 8 | 8 |
| v2, 64d | 2 | 10 |
| v2, 128d | 8 | 18 |

Có đồng thời vector 64d và 128d. Chỉ hai chunks COD đổi nội dung nên lượt cập nhật giảm từ 8 xuống 2 lần gọi (75% số lần gọi). Khi đổi dimension, khóa khác nên cả 8 nội dung hiện hành cần vector mới. Tổng 18 hàng bao gồm lịch sử, không đồng nghĩa 18 chunks hiện hành.

Mục đích là giảm tính toán thừa và giữ khả năng chuyển cấu hình embedding. Tầng sử dụng phải chọn đúng hash, model và dimension. Khóa vector theo nội dung có thể dùng chung cho các chunk cùng text; hệ thống thực tế cần ánh xạ chunk → vector riêng nếu muốn giữ đầy đủ nguồn gốc cho nhiều chunk trùng nội dung.

### M5 — Partition Pruning

Tạo bảng với `depot_buckets=4`, `region_truncate=2`. Nhóm 8 chunks theo 4 bưu cục và append riêng từng nhóm để tạo 4 file. Gọi explain với vùng `HN` và depot `HN-CG`.

Kết quả: `total_files=4`, `files_scanned=1`, `files_pruned=3`; trả đúng `CHUNK-COD-01A`, `CHUNK-COD-01B` theo thứ tự đã sắp xếp.

Mục đích là bỏ qua file không liên quan trước khi đọc. Lượt này bỏ qua 75% số file; đây không phải đo thời gian truy vấn hoặc số byte tiết kiệm. Bucket có thể va chạm, vì vậy vẫn cần lọc dòng trong file được đọc. Thuật toán bucket dùng MD5 của lab, không tương thích bucket Iceberg production.

### Stretch S1 — v2 → v3

Tạo bảng format v2, nạp 8 dòng, upgrade lên format v3 rồi logical delete `CHUNK-SLA-04B`. Snapshot cũ còn 8 dòng, snapshot mới còn 7 dòng. `format_version_after_upgrade=3`, `puffin_dv_created=True`, `row_ids_present=True`.

Bài học: phiên bản format bảng khác phiên bản corpus; sidecar biểu diễn thông tin xóa để đọc đúng snapshot. File `puffin/dv-*.json` chỉ mô phỏng deletion vector, không phải Puffin binary. Chưa chạy DuckDB/Spark hoặc SQL parity trên Iceberg thật. Engine cũng gắn `_row_id` khi append ở v2; kết quả có row ID ở v3 không chứng minh v3 là lần đầu engine tạo row ID.

## 4. Quyết định kỹ thuật

- Đọc manifest từ đĩa ở M1 để chứng minh dùng cấu hình đã lưu, tránh dựa hoàn toàn vào biến trong bộ nhớ.
- Dùng API engine để lấy số dòng, snapshot và kế hoạch pruning; không hard-code các kết quả thành công.
- Bắt đúng PermissionError và KeyError trong các drill tương ứng, để lỗi khác vẫn lộ ra thay vì bị che.
- Giữ vector cũ ở M4 để hỗ trợ cutover; đánh đổi là lưu trữ tăng và cần chọn đúng phiên bản khi sử dụng.
- Mỗi drill cần warehouse mới. Chạy lại vào cùng thư mục đã có bảng sẽ gây lỗi bảng tồn tại; script tái lập luôn tạo thư mục tạm mới.
- Tin cậy `chunk_hash` được cung cấp theo contract bài tập; nếu caller sửa text mà giữ hash cũ, có thể tái sử dụng vector sai. Pipeline thực tế cần bảo đảm hash khớp nội dung.

## 5. Khó khăn và cách xử lý

- CP0 có `.venv` Python 3.13 chưa cài dependencies. Đã giữ lại môi trường đó và tạo `.venv` Python 3.11.4 để cài đúng NumPy 2.0.2/pytest 8.4.2.
- Lần cài trong sandbox lỗi DNS/kết nối. Đã dùng quyền mạng được cấp để tải dependencies; không thay requirements.
- Starter ban đầu chạy không crash nhưng 8 test core thất bại. Sau triển khai, core đạt 8/8 và toàn suite đạt 35/35.
- Dễ nhầm expire đã xóa vật lý: bài làm lưu trạng thái file ngay sau expire trước khi cleanup để quan sát rõ ranh giới.
- Audit bổ sung kiểm tra nội dung trùng trong batch, chạy lại không đổi, đổi nội dung, đổi model, batch rỗng và kiểu dữ liệu manifest; tất cả đạt. Không có lỗi triển khai còn mở được phát hiện trong phạm vi kiểm tra này.

## 6. Tự đánh giá và sử dụng AI

| Tiêu chí | Bằng chứng kỹ thuật | Mức đối chiếu rubric |
|---|---|---|
| M1 | Snapshot 1001/1002, manifest, đọc lịch sử không rollback | Đủ hành vi cho 25 điểm |
| M2 | Đọc 8, chặn ghi trực tiếp, catalog ghi thành 9 | Đủ hành vi cho 10 điểm |
| M3 | Quan sát đầy đủ delete → expire → cleanup | Đủ hành vi cho 25 điểm |
| M4 | 8/2/8 calls, 18 hàng, hai dimension | Đủ hành vi cho 25 điểm |
| M5 | 4 file, đọc 1, bỏ 3, đúng chunk IDs | Đủ hành vi cho 15 điểm |
| S1 | 8/7 dòng, format 3, row IDs, sidecar | Đủ hành vi cho bonus +5 |

Đây là đối chiếu kỹ thuật với 100 điểm core và +5 stretch, không phải điểm chính thức. TA còn xem code, tính hợp lệ bài nộp và khả năng giải thích; test xanh không thay thế phần đó.

AI đã hỗ trợ cả triển khai, thực thi, audit và soạn báo cáo. Chưa có bằng chứng học viên tự chạy lại hoặc vấn đáp. Không mô tả những hoạt động đó là đã hoàn thành. Quy định repo yêu cầu báo cáo phản ánh việc tự làm và không dùng AI viết thay; vì bản hiện tại được soạn theo yêu cầu bằng AI, cần học viên đối chiếu quy định lớp trước khi dùng làm bài nộp.

## 7. Tài liệu tham khảo và tái lập

Chỉ dùng tài liệu/code trong repo: [student guide](../../docs/student_guide.md), [checkpoints](../../docs/CHECKPOINTS.md), [rubric](../../docs/RUBRIC.md), [rules](../../docs/RULES.md), [phạm vi mô phỏng](../../docs/references/README.md), [engine](../../lab/src/lakehouse_engine.py), bộ test được cấp. Không dùng lời giải supporter hoặc nguồn code bên ngoài.

Từ root repo chạy:

```bash
source .venv/bin/activate
python lab/results/reproduce.py
```

Script tạo lại log FROZEN/smoke/core/edge/stretch/all, manifest và observations từ code hiện tại; thay thế bằng chứng cũ khi chạy lại. Các kiểm tra audit chức năng cũng nằm trong script. Script dùng temporary warehouse nên không cần xóa dữ liệu bằng tay.

