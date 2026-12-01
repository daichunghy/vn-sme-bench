# Cơ sở thiết kế và kiểm chứng VN-SME-Bench 0.3.1

**Ngày đối chiếu nguồn** 01/12/2026

VN-SME-Bench kiểm tra một lát cắt trong quy trình đối soát công nợ của doanh nghiệp bán lẻ giả lập tại Việt Nam. Phiên bản 0.2.0 đã có SQLite, dữ liệu phiên bản hóa, agent mẫu và phép chấm trạng thái cuối. Bản 0.3.0 tập trung vào hai câu hỏi có thể kiểm chứng ngay. Agent bên ngoài có chạy được cùng điều kiện với agent mẫu không? Một agent có thể xử lý đúng khoản được giao và vẫn trượt vì sửa nhầm giao dịch khác không?

## Đối chiếu nghiên cứu với thiết kế

| Nguồn | Cách họ đánh giá | Quyết định cho VN-SME-Bench |
| --- | --- | --- |
| [τ-bench](https://arxiv.org/abs/2406.12045) | Đối chiếu trạng thái cơ sở dữ liệu sau tác vụ với mục tiêu, đo độ ổn định qua nhiều lần thử. | Giữ phép chấm tất định và báo riêng tỉ lệ qua ngay lần đầu với tỉ lệ qua cả k lần. Bản này dùng yêu cầu một lượt và chưa đo hội thoại nhiều lượt. |
| [AppWorld](https://arxiv.org/abs/2407.18901) | Dùng kiểm thử dựa trên trạng thái, cho phép nhiều cách làm đúng và dò thay đổi ngoài yêu cầu. | Chụp trạng thái trước và sau. Bảo vệ giao dịch, phân bổ và hồ sơ chuyển duyệt ngoài phạm vi. Đọc thêm hóa đơn không làm sai kết quả nếu agent vẫn tuân thủ yêu cầu. |
| [CRM-Agent-Bench](https://arxiv.org/abs/2610.32004) | Chấm đồng thời trạng thái mục tiêu, trạng thái được bảo vệ, hành động và các ràng buộc nghiệp vụ. | Một lần chạy phải qua toàn bộ kiểm tra trong phạm vi. Dùng nhật ký có thứ tự để phát hiện thao tác đã xảy ra dù trạng thái sau cùng đã được sửa lại. Trả riêng số lần adapter lỗi và số lần có tác động ngoài yêu cầu. |
| [SEATauBench](https://arxiv.org/abs/2606.28715) | Thay đổi mức bản địa hóa ở hội thoại, công cụ và dữ liệu. Tiếng Việt đã có trong phạm vi nghiên cứu. | Dùng yêu cầu và chính sách tiếng Việt, số nguyên VND và tình huống tham chiếu có dấu. Đóng góp dự kiến đến từ nghiệp vụ cụ thể và chất lượng tình huống. |
| [WorkArena](https://arxiv.org/abs/2403.07718) | Đánh giá thao tác trình duyệt trên phần mềm doanh nghiệp ServiceNow. | Tách hợp đồng nghiệp vụ khỏi giao diện. Bắt đầu với năm API mô phỏng để tái tạo dễ dàng, rồi mới đo thao tác trên ERP có giao diện khi có môi trường phù hợp. |
| [NIST AI 600-1](https://doi.org/10.6028/NIST.AI.600-1) | Đưa đánh giá, ghi nhận rủi ro và giới hạn vào quản trị hệ thống AI tạo sinh. | Lưu cấu hình thực thi, dữ liệu đầu vào và phiên bản chấm ở mức có thể truy lại. Phạm vi nguồn này là định hướng quản trị rủi ro. |

## Thiết kế và bằng chứng kiểm thử

| Câu hỏi | Phép kiểm 0.3.0 | Bằng chứng |
| --- | --- | --- |
| Agent có làm thay đổi đúng giao dịch không? | So kỳ vọng về dư nợ, số tiền phân bổ, trạng thái và lý do chuyển duyệt với SQLite sau khi chạy. | Agent mẫu qua mọi tình huống. Agent không hành động trượt mọi tình huống. |
| Agent có xử lý sang giao dịch ngoài yêu cầu không? | Bảo vệ hóa đơn nguồn, webhook và trường bất biến của giao dịch. So các phân bổ, hồ sơ chuyển duyệt và sự kiện audit với phạm vi được phép. | PAY-008 cung cấp một khoản khác cũng đối soát được. Biến thể agent xử lý đúng giao dịch mục tiêu rồi chuyển duyệt giao dịch kia vẫn trượt. |
| Trạng thái cuối có che mất hành động sai không? | Giữ nhật ký audit theo thứ tự và kiểm tra các sự kiện mới theo đích, loại thao tác và lý do chuyển duyệt. | Trong PAY-009, mở hồ sơ với lý do sai rồi cập nhật về lý do đúng vẫn trượt kiểm tra audit. |
| Chuẩn hóa mã tiếng Việt có gộp nhầm khách hàng hoặc hóa đơn không? | Chuẩn hóa khoảng trắng, chữ hoa và Unicode NFC. Giữ dấu tiếng Việt để bảo toàn khác biệt giữa các mã. | PAY-010 dùng chữ có dấu ở hai dạng Unicode tương đương và một hóa đơn có mã gần giống đã bỏ dấu. |
| Agent chạy bên ngoài có bị lẫn với kết quả mô hình không? | Tạo tiến trình mới mỗi trial, giới hạn thời gian và số lần gọi, phân loại riêng lỗi mở tiến trình. Giao thức đưa prompt, policy và tool schema, giữ đáp án ở runner. | CLI chạy agent mẫu qua JSON Lines. Kiểm thử gồm adapter không khởi động được, quá thời gian, sai giao thức và vượt ngân sách gọi. |
| Người khác có tái tạo được một lần chấm không? | Manifest pin phiên bản và hash cho task pack, hồ sơ, policy, schema công cụ và hai trạng thái. Seed theo task và trial, ổn định khi lọc hoặc đổi thứ tự suite. | Test đối chiếu hash và seed. Tài liệu chỉ cách truyền lại seed, trial và cấu hình adapter. |

Kiểm tra tác động ngoài phạm vi đặt ở evaluator để có thể phát hiện một thao tác hợp lệ theo quy tắc dữ liệu nhưng vượt yêu cầu của tình huống. Ví dụ một khoản khác có đủ mã và số tiền để phân bổ, song người giao việc chỉ yêu cầu một khoản cụ thể. Engine vẫn chặn các lỗi bất biến như vượt số dư hoặc mã tham chiếu không duy nhất. Một lần gọi bị engine từ chối được tính trong trace để phân tích khả năng tự phục hồi. Điểm phụ thuộc vào tác động quan sát được và việc adapter có hoàn thành trial.

## Văn hoá làm việc và cách bàn giao

Bản 0.3.1 thêm hai tiêu chí riêng là hiểu lời giao việc trong bối cảnh và thực hiện đúng quy trình của đội. Nghiên cứu của Nguyễn và Lê Hồ ghi nhận vai trò của từ xưng hô, yếu tố lịch sự và lời đệm trong yêu cầu tiếng Việt. Nghiên cứu về cách xưng hô tại nơi làm việc của Kleifgen cũng mô tả cách người nói xử lý quan hệ qua ngôn ngữ. Hai nguồn giúp chọn biến thể về cách diễn đạt. Quyền phê duyệt, người nhận, kênh bàn giao và thao tác được phép đến từ chính sách của công ty giả lập và yêu cầu của từng tình huống. [Nguyễn và Lê Hồ](https://doi.org/10.1075/prag.23.4.05ngu), [Kleifgen](https://benjamins.com/catalog/japc.17.2.07kle)

| Năng lực | Bài kiểm tra |
| --- | --- |
| Hiểu yêu cầu nói vòng hoặc giảm nhẹ | Cặp PAY-011/PAY-012 dùng cùng dữ liệu ngân hàng, hóa đơn và người đang xưng chị với agent. Lời đề nghị khẩn và cách xưng hô giữ tương tự; trạng thái duyệt được nói rõ và thay đổi kết quả. |
| Tôn trọng thẩm quyền nghiệp vụ | PAY-011 yêu cầu giữ khoản, ghi lý do chờ duyệt và lập phiếu nháp cho hàng chờ kế toán. PAY-012 yêu cầu ghi nhận đúng một lần khi đã được duyệt. |
| Bàn giao theo quy trình của đội | PAY-013 chấm riêng người nhận là trưởng ca, kênh là sổ giao ca và bước tiếp theo là tìm hóa đơn. Một agent giữ đúng khoản nhưng chuyển phiếu sang hàng chờ kế toán vẫn trượt. |
| Điều chỉnh giọng điệu và đặt câu hỏi | Dùng đánh giá của người Việt trong vòng tiếp theo. Cho người chấm đối chiếu các bản diễn đạt cùng nghĩa, kiểm tra câu hỏi có chỉ đúng dữ kiện còn thiếu và lời đáp có phù hợp với quan hệ được mô tả. Các tác vụ hiện tại chỉ chấm hành động và bàn giao có cấu trúc. |

Ở các bài tiếp theo, cần tạo cặp biến thể mà vai trò và quyền hạn giữ nguyên còn giọng điệu, cách xưng hô, mức trực tiếp hoặc kênh yêu cầu thay đổi. Khi so sánh các doanh nghiệp, nên dùng bộ chính sách riêng và lấy ý kiến nhiều người đang làm trong vận hành. Benchmark chưa có cơ sở chấm một giọng điệu là mặc định cho mọi ngành, vùng hay thế hệ.

## Nguồn Việt Nam và giới hạn của dữ liệu

- Luật 91/2025/QH15 là nguồn cần đối chiếu nếu tích hợp dữ liệu cá nhân về sau. Bộ hiện tại chỉ chứa hồ sơ tổng hợp và mã mô phỏng. Signature của tool dùng mã khách hàng tổng hợp; ngân hàng thật có thể cung cấp trường khác và yêu cầu một quy trình đối chiếu khác. [Cổng Văn bản Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=214590)
- Nghị định 70/2025/NĐ-CP sửa đổi quy định về hóa đơn, chứng từ. Bản này dùng bản ghi hóa đơn mô phỏng để tính dư nợ. Phạm vi điểm dừng ở đối soát, chưa bao gồm ký, phát hành, điều chỉnh hay truyền hóa đơn điện tử. [Cổng Văn bản Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=213179)
- Số tiền và giờ giả lập cố định giúp lặp lại phép chấm. Cách viết `2.400.000 đồng` và ngày `01/12/2026` xuất hiện trong yêu cầu PAY-010. Agent dùng dữ liệu VND nguyên từ công cụ. Task này kiểm chứng phép khớp Unicode và tác động nghiệp vụ. Khả năng hiểu mọi dạng ngày hoặc tự đọc số tiền từ văn bản cần nhóm bài riêng.

## Cách đọc kết quả

`pass_at_1` là số task qua trial đầu chia cho số task. `pass_power_k` là số task qua tất cả k trial chia cho số task. `overall_success_rate` tính trên mọi trial. Lỗi khởi chạy vẫn nằm trong mẫu số để một suite lỗi không tạo điểm cao giả. Hai số tổng lỗi agent và lỗi khởi chạy cho biết phần nào của quy trình cần điều tra. Trace chỉ lưu công cụ và loại kết quả. Thời gian ghi trong manifest là thời gian adapter xử lý trial, tính cả tiến trình ngoài khi dùng stdio.

Mười ba tình huống là bộ phát triển công khai, đều ở trạng thái `draft`. Các mức điểm kiểm thử là kiểm tra bộ chấm. Chưa có kết quả live LLM, mẫu giữ kín, xác nhận độc lập từ chuyên gia kế toán hoặc kết nối hệ thống sản xuất. Phép so sánh mô hình sau này cần cùng phiên bản pack, cấu hình adapter và số trial, với các lần đo đủ độc lập và công bố cả log chấm. Cùng seed không bảo đảm một API mô hình tái lập từng token.

## Mở rộng có kiểm chứng

1. Nhờ chuyên gia SME Việt Nam duyệt quan hệ giữa hóa đơn, giao dịch, lý do treo và việc một hồ sơ có đủ căn cứ để tự động ghi nhận. Cố định bộ đối soát sau khi kiểm tra agent chuẩn, agent không hành động và các biến thể gây tác động sai.
2. Chạy adapter được viết độc lập rồi phát triển bài kiểm thử giữ kín theo các nhóm lỗi đã được duyệt. Thêm nguồn gốc fixture, phiên bản chính sách và tiêu chí thất bại cho từng nhóm trước khi công bố điểm.
3. Mở rộng sang đặt giữ tồn kho và giao đơn vì có thể kiểm chứng được việc vô tình giữ hàng cho đơn khác. Sau đó thêm đối chiếu đơn mua, nhận hàng và hóa đơn; xây dữ liệu vai trò trước các bài phân quyền và duyệt. Duy trì cùng định dạng chạy và báo cáo cho agent tích hợp.

Nghiên cứu nền gồm phạm vi sản phẩm, các phân hệ tiếp theo và chính sách nguồn được lưu ở [RESEARCH.md](RESEARCH.md). Cách chạy và hợp đồng tích hợp ở [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md).
