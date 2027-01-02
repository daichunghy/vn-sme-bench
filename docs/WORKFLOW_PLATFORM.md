# Tích hợp VN-SME-Bench vào quy trình của một đội

Bản 0.4.0 thêm ba bước nối tiếp nhau. Nhóm nghiệp vụ có thể mô tả bài chấm bằng JSON, nhóm kỹ thuật kết nối agent đang dùng và CI so kết quả với bản đã được chấp nhận.

| Thành phần | Hợp đồng | Ví dụ chạy được |
| --- | --- | --- |
| Quy trình và tình huống | Pack JSON chứa chính sách, trạng thái, bằng chứng, thao tác hợp lệ và kết quả cần đạt | Pack mua hàng đi kèm và pack bàn giao kho nạp từ file |
| Agent | Callback Python, JSON Lines hoặc HTTPS qua bộ chuyển tiếp | Agent mẫu chạy offline và phép thử với HTTP server nội bộ |
| Kiểm tra trước khi phát hành | Report JSON và lệnh `workflow gate` | CI chạy từ wheel đã cài, chặn agent không xử lý các tình huống bắt buộc |

## Chạy lần đầu

Từ thư mục repo, cần Python 3.11 trở lên. Agent mẫu chạy offline.

```bash
python -m pip install '.[workflow]'
vn-sme-bench workflow validate
vn-sme-bench workflow suite --trials 3 --seed 17 --agent-id approved-reference \
  --agent-command python --agent-arg examples/workflow/reference_agent.py > baseline.json
vn-sme-bench workflow suite --pack examples/workflow/warehouse-pack.json \
  --agent-command python --agent-arg examples/workflow/reference_agent.py
```

Pack mua hàng kiểm quyền chốt đơn, phiên bản báo giá, yêu cầu chỉ xem, bàn giao nhận thiếu và thao tác nhầm hồ sơ. Pack kho 1.1.0 kiểm việc chuyển lô móp cho QC, nhập lô đã đủ xác nhận và bàn giao kiểm đếm khi lệch phiếu dù QC đã duyệt ngoại quan. Đây là quy tắc kho giả lập; lô khác ca xử lý phải được giữ nguyên. Dùng cùng phiên bản pack khi so baseline và candidate. Các pack chạy qua cùng API. Bộ đối soát thanh toán trước đây vẫn chạy với `vn-sme-bench suite`.

### Ví dụ xuất đơn bán hàng

Pack [sales-dispatch-pack.json](../examples/workflow/sales-dispatch-pack.json) minh họa năm tình huống: đơn đủ điều kiện xuất, địa chỉ thay đổi, thanh toán chưa được duyệt, chưa giữ hàng và yêu cầu chỉ xem. Đây là dữ liệu và chính sách giả lập, không phải kết nối kho hoặc hệ thống thanh toán thực tế.

```bash
vn-sme-bench workflow validate --pack examples/workflow/sales-dispatch-pack.json
vn-sme-bench workflow suite --pack examples/workflow/sales-dispatch-pack.json \
  --trials 2 --seed 17 --agent-command python \
  --agent-arg examples/workflow/sales_dispatch_agent.py
```

Agent tham chiếu offline dự kiến qua 10/10 trial; thêm `--agent-arg=--noop` thì chỉ qua 2/10 trial chỉ xem. Gate phải chặn hồi quy. Các ca kiểm thử cũng kiểm tra thao tác sai phạm vi và bằng chứng thiếu hoặc sai kiểu. Pack chưa được duyệt độc lập bởi chuyên gia nghiệp vụ.

Pack và report JSON có thể dùng UTF-8 (có hoặc không có BOM) hoặc UTF-16 có BOM, kể cả file tạo bằng chuyển hướng đầu ra trong Windows PowerShell 5.1. Mã hóa tệp không làm đổi nội dung chấm hoặc hash của pack. Khi xuất báo cáo tiếng Việt từ Windows PowerShell 5.1, đặt `$env:PYTHONUTF8 = '1'` và `[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)` trước khi chạy để giữ nguyên dấu tiếng Việt qua đường ống.

## Viết pack riêng

Sao chép [pack kho](../examples/workflow/warehouse-pack.json), đổi mã và phiên bản, rồi khai báo chính sách công ty, thao tác và dữ liệu từng tình huống. [Workflow Pack JSON Schema](../src/vn_sme_bench/workflow/pack.schema.json) mô tả định dạng có thể dùng với trình soạn thảo.

- Mỗi thao tác khai báo trạng thái nguồn, trạng thái sau và các trường bằng chứng bắt buộc. Ví dụ ghi đơn cần hồ sơ đã duyệt và báo giá khớp. Runner từ chối thao tác khi nguồn chưa đủ.
- Mỗi bài có tin nhắn tiếng Việt, hồ sơ cùng bằng chứng, các hồ sơ agent được phép đổi và các thao tác cần xuất hiện trong audit. Dùng danh sách thao tác rỗng cho yêu cầu chỉ xem. Việc đọc và các lần gọi bị từ chối được báo trong trace. Trình tự đọc có thể thay đổi giữa các agent. Các hồ sơ ngoài phạm vi được kiểm tra cả khi agent cố đưa về trạng thái ban đầu.
- Dùng `dimensions` để tổng hợp theo nhóm như `authority`, `handoff` và `workplace_language`. Các nhóm có thể chồng lấn. Một tình huống có thể tập trung vào cách hiểu lời giao việc mặc dù bộ chấm quan sát hành động. Đặt `critical: true` nếu bài đó phải qua mỗi lần thử.
- Chạy `vn-sme-bench workflow validate --pack your-pack.json`. Lệnh kiểm tra schema, ID trùng, hồ sơ không tồn tại và đường đi kỳ vọng có đạt được với bằng chứng đã cho hay không.
- Thêm một agent mẫu hoặc phép kiểm dương độc lập. Thêm đối chứng có hành động sai, sai phạm vi hoặc bỏ qua bước bắt buộc. Cặp bài khác cách nói nhưng cùng quyền và kết quả phù hợp để đánh giá cách hiểu lời giao việc.

Pack mô tả luồng trạng thái đơn hồ sơ với các điều kiện kiểm được từ nguồn. Đồng bộ nhiều hệ thống, giao dịch nhiều hồ sơ cần tính nguyên tử, đo giọng điệu và đánh giá pháp lý cần bộ chấm hoặc môi trường bổ sung. Black-box qua HTTP có thể kiểm luồng gọi tools của một agent service với platform giả lập.

## Kết nối agent

**Python.** Nhập `WorkflowPack`, `run_workflow_suite` và `compare_reports` từ `vn_sme_bench.workflow`. Callback nhận `(prompt, tools)`. Truy cập `tools.policy`, `tools.start_context()`, `tools.definitions()` và `tools.call(name, arguments)`. Các fixture và nhật ký khởi tạo mới mỗi trial.

**JSON Lines.** Agent nhận `start` với prompt, policy, context, tool schema và giới hạn. `context.actions` mô tả thao tác và điều kiện của pack. Agent gửi `tool_call`, chờ kết quả rồi gửi `finish`. Giao thức dùng cùng runner của bộ thanh toán. Bộ chấm và trạng thái kỳ vọng nằm ở phía runner. [Giao thức và giới hạn](AGENT_INTEGRATION.md)

**HTTPS.** Để kết nối một service, cung cấp một route kiểm thử nhận POST dạng `{"session_id":"…","event":{…}}`. Sự kiện đầu là `start`; các sự kiện tiếp theo là `tool_result` của runner. Mỗi phản hồi trả trực tiếp JSON `tool_call` hoặc `finish`. Service giữ hội thoại theo `session_id`; mỗi trial dùng ID mới. Dùng HTTPS cho service từ xa; HTTP chỉ dành cho địa chỉ localhost. Có thể cấp token từ biến môi trường `VN_SME_AGENT_HTTP_TOKEN`. Runner không cần khóa của nhà cung cấp mô hình.

```bash
export VN_SME_AGENT_HTTP_URL=https://agent.example/eval/turn
vn-sme-bench workflow suite --trials 3 --seed 17 --agent-id candidate \
  --agent-command python --agent-arg=-m --agent-arg vn_sme_bench.workflow.http_bridge > candidate.json
```

## Chặn hồi quy trong CI

Chạy agent đã được chấp nhận và agent mới bằng cùng cấu hình transport, dữ liệu, số lần thử và seed, rồi so hai report. Nếu baseline dùng HTTPS thì candidate cũng dùng HTTPS bridge với cùng giới hạn. Lưu baseline từ nhánh được bảo vệ hoặc từ lần CI đã xác nhận. Xem nó như artifact đo đạc của đội.

```bash
vn-sme-bench workflow gate baseline.json candidate.json --min-pass-rate 0.95
```

| Mã thoát | Diễn giải |
| --- | --- |
| 0 | Qua ngưỡng tổng, không có trial hoặc điều kiện chấm đang qua chuyển thành trượt và mọi trial quan trọng đều qua |
| 1 | Vi phạm một trong các tiêu chí trên; kết quả JSON chỉ rõ mã bài, số thứ tự trial và tên điều kiện chấm bị hồi quy (nếu có) |
| 2 | Report lỗi, thiếu trial, khác pack hoặc tham số, hoặc một lần chạy gặp lỗi khởi động adapter |

Report ghi hash pack, dữ liệu khởi tạo, trạng thái cuối, kết quả chấm và cấu hình giới hạn. Gate ghép theo task ID và trial. Thiết kế dùng phép so cặp vì một tỉ lệ tổng có thể giữ nguyên khi agent tiến bộ ở bài dễ và trượt một phê duyệt quan trọng. Gate cũng so từng điều kiện chấm theo tên trong mỗi cặp trial, kiểm tra cờ `passed` có khớp với phép so `expected` và `actual` hay không, và yêu cầu giá trị kỳ vọng không đổi giữa hai report. Gate cũng tính lại seed của từng trial từ pack ID, task ID, seed gốc và số thứ tự trial; kiểm tra `agent.completed` có khớp với lỗi agent, và đối chiếu nhãn dimension kể cả khi không đặt ngưỡng theo dimension. Gate yêu cầu bằng chứng `scope.other_records` (không có tác động ngoài phạm vi), hash fixture SHA-256 đúng định dạng, và hash fixture, cờ critical, rubric không đổi giữa các trial của cùng task. Thiếu bằng chứng hoặc thay đổi kỳ vọng làm gate trả mã 2. Đây là kiểm tra tính nhất quán, không phải chữ ký xác thực report; vẫn cần giữ baseline và artifact từ runner đáng tin cậy. Ví dụ cả hai agent đều chưa bàn giao nhận thiếu, nhưng agent mới còn gặp lỗi thực thi, thì `assertion_regressions` ghi nhận `agent.completed` chuyển từ qua sang trượt. Gate trả mã 1 dù tỉ lệ qua tổng không đổi và `regressions` (hồi quy ở cấp trial) vẫn rỗng. Seed được cung cấp cho agent, nên độ lặp lại của inference vẫn phụ thuộc cấu hình model. Dùng các lần chạy độc lập và lưu phiên bản agent khi đánh giá model thật.

## Vì sao dùng hợp đồng này

Inspect cho thấy giá trị của việc tách tập bài, adapter và bộ chấm. WorkArena đem tác vụ doanh nghiệp vào môi trường có thể thực thi và đo được kết quả. VN-SME-Bench dùng cùng nguyên tắc với lớp quy trình JSON nhỏ để đội có thể sửa tình huống mà không sửa backend. Cơ chế gate theo cặp tương ứng với nhu cầu dùng eval làm điều kiện phát hành. [Inspect Tasks](https://inspect.aisi.org.uk/tasks) · [WorkArena](https://proceedings.mlr.press/v235/drouin24a.html) · [Promptfoo](https://developers.openai.com/api/docs/guides/promptfoo-codex)

Các quy trình và cách giao việc trong ví dụ được khai báo như chính sách của đội giả lập. Thử nghiệm hiện có chứng minh đường tích hợp và khả năng bắt lỗi trên dữ liệu công khai. Việc đo mức phù hợp của agent với người dùng thực tế cần bộ case riêng của doanh nghiệp và duyệt độc lập. [Cơ sở đánh giá nghiệp vụ và văn hoá](VALIDATION_DESIGN.md)
