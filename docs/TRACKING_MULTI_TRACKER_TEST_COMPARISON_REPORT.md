# So sánh UCMCTrack, OC-SORT và DeepSORT trên UA-DETRAC test

Ngày phân tích: **02/12/2026**. Run nguồn: `test_eval_run_02_e10_v2`, experiment `cs331_uadetrac_universal_test_e10_v1`. Báo cáo chỉ đọc kết quả đã lưu; không chạy lại detector, tracking, tuning hoặc evaluation, không sửa cấu hình frozen.

## 1. Kết luận chính

**UCMCTrack là lựa chọn tốt nhất về HOTA và chất lượng liên kết ID trong ba cấu hình đã chạy. OC-SORT là lựa chọn tốt nhất về tốc độ đo được, FP và MOTA. DeepSORT có FN thấp nhất nhưng chưa thể hiện được lợi thế liên kết ngoại hình với cấu hình MobileNet/CPU hiện tại.** Đây là kết luận về các implementation, detector, tham số và protocol cụ thể, không phải thứ hạng phổ quát của ba thuật toán.

- UCMCTrack: HOTA **79,0223**, IDF1 **87,7440**, AssA **81,4305**; IDSW **296**, Frag **4.443**.
- OC-SORT: HOTA **78,2643**, MOTA **82,4901**; FP **39.753**, FPS pooled **124,54**.
- DeepSORT: HOTA **77,9431**, FN **63.919**, IDSW **858**, FPS pooled **6,20**.
- UCMCTrack đứng đầu HOTA ở **23/40** sequence; OC-SORT ở **11/40**, DeepSORT ở **6/40**. Không có tracker thắng mọi cảnh.
- Nghiên cứu trước có cùng tên metric trên UA-DETRAC, nhưng chưa xác nhận được một nghiên cứu có đủ detector, GT preprocessing, IoU, aggregation và runtime giống lần chạy này. **Không dùng các bảng tham khảo để tuyên bố vượt SOTA hoặc benchmark PR-MOTA gốc.**

## 2. Nguồn dữ liệu và kiểm tra tính nhất quán

Nguồn trực tiếp là [thư mục Drive do người dùng cung cấp](https://drive.google.com/drive/folders/1sm3EVtPxG2zMQ7yL0k1VSQha31QqmLEW), đặc biệt `exports/{combined_metrics.csv,overall_comparison.csv,per_sequence_metrics.csv,runtime_report.json,evaluation_report.json}`, `experiment_provenance.json`, `experiment_manifest.json` và `code_used.zip`.

Bản sao chỉ đọc phục vụ báo cáo nằm tại [sources](../outputs/presentation/multi_tracker_test_comparison/sources). [audit.json](../outputs/presentation/multi_tracker_test_comparison/audit.json) ghi các kiểm tra:

1. SHA-256 các bảng/JSON/code ZIP đã tải khớp manifest; **cả sáu PNG người dùng đính kèm cũng khớp checksum** của run này.
2. Đủ **120 dòng tracker–sequence**, mỗi tracker có đúng 40 sequence, cùng danh sách test; không thay bảng test bằng các lượt tuning.
3. Với mỗi tracker, tổng count per-sequence khớp combined: TP, FP, FN, IDSW, Frag; `TP + FN = GT`.
4. Cùng **626.085 GT observations sau preprocessing** và **56.167 frame chấm điểm**. Công thức MOTA khớp count đã lưu.
5. FPS pooled khớp **56.340 frame tracking / tổng thời gian tracking**. Không dùng 56.167 frame evaluation làm tử số runtime.

`combined_metrics.csv` có bốn chữ số thập phân cho score và được dùng để tính chênh lệch. `overall_comparison.csv` và PNG chỉ trình bày số làm tròn. Không đọc thêm chữ số từ vị trí điểm trên scatter plot.

### Điều kiện thực nghiệm

| Hạng mục | Điều kiện đã lưu |
|---|---|
| Dataset | UA-DETRAC canonical v1.1, 40 test sequences, 960×540, 25 FPS |
| Detector chung | E10-yolo26l-full-masked-rfs; CSV xuất từ `best.pt`, imgsz 960, confidence export ≥0,05, NMS IoU 0,7 |
| Chấm lớp | Class-agnostic: một lớp vehicle; không phải bốn leaderboard class-aware |
| Timeline | Tracker chạy đủ 56.340 frame; chấm 56.167 frame có entry XML, giữ ID qua khoảng thiếu annotation |
| Ignore | Protocol v2: lọc cả GT và prediction bằng vùng ignore theo policy đã đóng băng |
| Metrics | TrackEval combined; CLEAR/Identity IoU 0,7; HOTA/DetA/AssA trên alpha 0,05–0,95 |
| Frozen configuration | DeepSORT confidence 0,4; OC-SORT det_thresh 0,5; UCMCTrack conf 0,4, HP/CMC bật, interpolation tắt, fix_coasting bật |
| Camera UCMCTrack | 40/40 test calibration reviewed; cùng snapshot physical cuối, không phải homography cũ |
| Runtime environment | Colab Linux, Python 3.13.18, PyTorch 2.14.1+cpu, 8 logical CPUs được báo cáo, CUDA false, không GPU |

Cùng CSV nguồn không có nghĩa ba tracker giữ cùng tập detection: các ngưỡng confidence và lifecycle đã được chọn riêng trên validation. Đây là so sánh các pipeline đã tuning, không phải phép cô lập riêng association với mọi ngưỡng bằng nhau. Provenance ghi DeepSORT/OC-SORT tái sử dụng tracking từ `test_eval_run_01` và chấm theo policy mới; đó không phải các lần lặp runtime độc lập trong run 02.

## 3. Bảng kết quả tổng hợp

Score theo thang 0–100; count là số nguyên. Dấu ↑/↓ chỉ chiều mong muốn. In đậm là tốt nhất trong ba cấu hình.

| Metric | UCMCTrack | OC-SORT | DeepSORT |
|---|---:|---:|---:|
| HOTA ↑ | **79,0223** | 78,2643 | 77,9431 |
| DetA ↑ | **77,1307** | 76,8135 | 76,9456 |
| AssA ↑ | **81,4305** | 80,2182 | 79,4436 |
| IDF1@0,7 ↑ | **87,7440** | 86,9107 | 86,1040 |
| MOTA@0,7 ↑ | 82,4372 | **82,4901** | 81,9898 |
| MOTP@0,7 ↑ | 88,5407 | **88,5892** | 88,5244 |
| IDSW ↓ | **296** | 305 | 858 |
| Frag ↓ | **4.443** | 4.545 | 4.551 |
| FP ↓ | 45.413 | **39.753** | 47.982 |
| FN ↓ | 64.249 | 69.569 | **63.919** |
| TP ↑ | 561.836 | 556.516 | **562.166** |
| FPS pooled, phạm vi tracking ↑ | 36,54 | **124,54** | 6,20 |
| FPS wall pooled ↑ | 34,87 | **107,66** | 6,02 |
| Macro mean HOTA | **79,70** | 79,22 | 78,81 |
| Std HOTA giữa sequence | 8,13 | 8,88 | 8,80 |

Combined HOTA dùng hàm combine của TrackEval, không phải trung bình số học 40 video. Macro mean xem mỗi video có trọng số bằng nhau. Std ở đây mô tả khác biệt giữa cảnh; **không phải confidence interval hoặc độ lệch giữa các lần chạy lặp**. Không kết luận ý nghĩa thống kê từ các chênh lệch nhỏ.

## 4. Giải thích các đánh đổi

### 4.1. UCMCTrack: lợi thế liên kết lớn hơn lợi thế DetA

So với OC-SORT, UCMCTrack tăng **0,7580 HOTA**, **0,8333 IDF1**, **1,2123 AssA**, nhưng chỉ tăng **0,3172 DetA**. So với DeepSORT, các mức tương ứng là **1,0792 / 1,6400 / 1,9869 / 0,1851**. DetA của ba tracker khá gần nhau; phần khác biệt association nổi bật hơn về điểm số. Không phân bổ phần trăm đóng góp của AssA/DetA vào HOTA: metric được tính theo từng alpha trước khi tổng hợp, không thể dùng trực tiếp căn tích của hai số trung bình để phân rã nhân quả.

UCMCTrack có ít hơn DeepSORT **562 IDSW**, tương đương **65,50%**, nhưng chỉ ít hơn OC-SORT **9 IDSW**, tương đương **2,95%**. Vì vậy câu “giữ ID tốt hơn rõ rệt” có bằng chứng mạnh hơn khi đối chiếu DeepSORT; với OC-SORT, cần dựa thêm AssA/IDF1 và tránh phóng đại chênh lệch 9 switch.

Cơ chế phù hợp với kết quả: UCMCTrack chiếu điểm đáy giữa bbox và uncertainty xuống ground plane, dùng Kalman và Mapped Mahalanobis Distance; implementation đồ án còn có boundary covariance, coasting correction, HP và affine CMC. Tuy nhiên bảng giữa ba tracker **không tách được lợi ích riêng của homography, CMC hay từng bản vá**. Cơ chế gốc được mô tả trong [Yi et al., UCMCTrack, AAAI 2024](https://arxiv.org/abs/2312.08952).

### 4.2. OC-SORT: MOTA cao hơn nhờ tổng lỗi thấp hơn, không phải IDF1 cao hơn

So với UCMCTrack, OC-SORT có **ít hơn 5.660 FP**, nhưng **nhiều hơn 5.320 FN và 9 IDSW**. Tổng lỗi MOTA vì vậy thấp hơn **331 observation**:

```text
UCMCTrack: FP + FN + IDSW = 109.958
OC-SORT:   FP + FN + IDSW = 109.627
GT chung:                  626.085
ΔMOTA(OC − UCMC) = 100 × 331 / 626.085 ≈ 0,0529 điểm
```

MOTA nhỉnh hơn rất nhỏ đi cùng đánh đổi precision/coverage. Không gọi OC-SORT thắng tổng thể, cũng không gọi nó kém vì FN cao hơn khi chưa xét FP. Cấu hình OC-SORT giữ detection từ 0,5, còn UCMCTrack dùng 0,4; đây là một yếu tố có thể góp phần vào đánh đổi, chưa phải chứng minh nguyên nhân duy nhất.

OC-SORT dùng quan sát để hiệu chỉnh hạn chế của mô hình chuyển động SORT khi có mất quan sát/chuyển động phi tuyến. Nó không chạy mạng appearance trong cấu hình này, phù hợp với tốc độ đo được. Xem [Cao et al., OC-SORT, CVPR 2023](https://arxiv.org/abs/2203.14360).

### 4.3. DeepSORT: recall tốt không đủ bù sai liên kết và FP

DeepSORT có ít hơn UCMCTrack **330 FN** (khoảng **0,51%** FN của UCMCTrack), nhưng nhiều hơn **2.569 FP**, **562 IDSW** và **108 Frag**. Lợi thế coverage nhỏ không chuyển thành HOTA/IDF1 tốt nhất.

Code snapshot sử dụng `deep-sort-realtime` 1.3.2, MobileNetV2/ImageNet, `embedder_gpu=False`, không phải vehicle-ReID chuyên biệt. Appearance có thể kém phân biệt xe tương tự và tốn compute trên CPU; bảng tổng hợp phù hợp với giả thuyết này nhưng không thay thế ablation feature/association trace. Không kết luận mọi DeepSORT hoặc appearance tracker đều yếu/chậm. Paper gốc dùng deep association metric học từ person-ReID và báo cáo lợi ích trong ngữ cảnh của nó: [Wojke et al., 2017](https://arxiv.org/abs/1703.07402).

## 5. Khác biệt theo sequence: không có một tracker thắng mọi cảnh

Dùng số per-sequence bốn chữ số, UCMCTrack thắng OC-SORT **26/40**, thua **14/40**; thắng DeepSORT **31/40**, thua **9/40**. Số video đứng đầu cả ba lần lượt **23 / 11 / 6**. Không có hòa ở độ chính xác CSV; riêng MVI_40851 nhìn như hòa UCMCTrack–DeepSORT khi làm tròn hai chữ số.

| Sequence | UCMC HOTA | OC-SORT HOTA | DeepSORT HOTA | Δ UCMC − OC | Ý nghĩa đọc bảng |
|---|---:|---:|---:|---:|---|
| MVI_40762 | **69,7551** | 64,2377 | 64,5312 | +5,5174 | Lợi thế UCMC lớn nhất so với OC |
| MVI_40864 | **66,3804** | 61,8903 | 62,5160 | +4,4901 | UCMC tốt hơn nhưng cả ba còn thấp |
| MVI_40763 | **67,9579** | 64,0850 | 63,6647 | +3,8729 | Lợi thế rõ ở video này |
| MVI_39031 | 78,5913 | 82,9536 | **83,2699** | −4,3623 | Bất lợi UCMC lớn nhất so với OC |
| MVI_39511 | 67,4406 | **70,9991** | 70,1715 | −3,5585 | OC tốt hơn trong cảnh này |
| MVI_40761 | **54,4707** | 51,5502 | 50,8432 | +2,9205 | Khó nhất theo mean HOTA của ba tracker |

Sáu ví dụ được chọn **sau khi xem kết quả** theo cực trị ΔHOTA và video khó nhất; không đại diện ngẫu nhiên cho toàn test. MVI_40711 cũng đáng audit: OC HOTA 74,9998, UCMC 72,4995; OC giảm 568 FP, tăng 87 FN so với UCMC, cả hai đều 0 IDSW. Tức thua HOTA không nhất thiết đi cùng nhiều switch hơn.

MVI_39031 có IDSW UCMC/OC/Deep chỉ **1/0/1** nhưng IDF1 **87,5434/96,0796/96,1559**: ít IDSW không bảo đảm quỹ đạo có identity assignment tốt toàn cục. Cần xem phân mảnh/quãng gán sai dài và association trace để xác định nguyên nhân, không suy lỗi homography chỉ từ metric tổng hợp.

Hướng phát triển từ các trường hợp này: audit association và geometry ở MVI_39031/MVI_39511; phân tích coverage/ignore/lifecycle ở MVI_40711; ưu tiên MVI_40761/MVI_40864 cho kiểm tra occlusion và mất detection. Các đề xuất là việc cho vòng nghiên cứu tiếp theo trên validation/diagnostic phù hợp; **không tuning tiếp trên test đã báo cáo**.

## 6. Runtime: kết quả CPU hữu ích, có giới hạn phạm vi đo

| Tracker | Tracking seconds | Wall seconds | FPS pooled | Wall FPS | Sequence có FPS <25 |
|---|---:|---:|---:|---:|---:|
| UCMCTrack | 1.541,926 | 1.615,574 | 36,54 | 34,87 | 7/40 |
| OC-SORT | 452,381 | 523,319 | 124,54 | 107,66 | 0/40 |
| DeepSORT | 9.092,391 | 9.360,912 | 6,20 | 6,02 | 39/40 |

Theo pooled FPS đã báo cáo, OC-SORT nhanh **3,41 lần** UCMCTrack và **20,09 lần** DeepSORT. Hai cấu hình UCMC/OC vượt tốc độ video 25 FPS về throughput pooled; UCMC không đạt 25 FPS ở mọi sequence. Đây không phải độ trễ từng frame hay FPS end-to-end gồm detector.

Các timer trong `sources/code_used.zip` không hoàn toàn đồng nhất: `CS331-Vehicle-Tracking/scripts/run_tracking.py:129` đo vòng đọc frame → update → ghi output; `UCMCTrack/scripts/run_ucmc_single_seq.py:337` cộng CMC + mapping + tracker + postprocess, với CMC có khả năng cache. Wall FPS đáng đưa kèm để thấy overhead. Run 02 tái sử dụng DeepSORT/OC-SORT từ run 01, không có phép benchmark lặp kiểm soát cold/warm cache; chưa có đầy đủ CPU model, effective thread count hoặc profiling từng backend. Không biến tỷ lệ FPS này thành tuyên bố tốc độ nội tại của thuật toán trên mọi phần cứng. DeepSORT không GPU là giới hạn đặc biệt cần nói khi bảo vệ.

## 7. Nghiên cứu trước trên UA-DETRAC và mức độ so sánh được

### 7.1. Tham chiếu gần nhất có HOTA/DetA/AssA và 40 test sequences

[Dikilitaş & Sayar, Sensors 2026, Table 11](https://www.mdpi.com/1424-8220/26/21/6815) đánh giá trên 40 UA-DETRAC test sequences, dùng YOLO11 COCO weights không fine-tune. Đổi score 0–1 sang 0–100:

| Pipeline trong nghiên cứu | HOTA | DetA | AssA | IDF1 | MOTA |
|---|---:|---:|---:|---:|---:|
| YOLO11-m + ByteTrack | 66,4 | 61,0 | 72,8 | 78,5 | 67,1 |
| YOLO11-m + BoT-SORT | 68,1 | 62,7 | 74,5 | 79,0 | 68,4 |
| YOLO11-m + OC-SORT | 66,7 | 62,2 | 72,1 | 77,3 | 68,2 |

Các score của ba pipeline đồ án cao hơn về số học; **không suy ra tracker tốt hơn**. Nghiên cứu dùng detector khác, 675.774 bbox theo mô tả dữ liệu, còn đồ án chấm 626.085 GT observations sau policy; chưa xác nhận CLEAR/Identity IoU 0,7 và parity xử lý GT/ignore/aggregation. Không lấy AP IoU 0,5 của paper làm ngưỡng tracking. Cùng 40 video và tên metric mới chỉ tạo được tham chiếu bối cảnh.

### 7.2. Tham chiếu MOTA/IDF1 với tập con hoặc split khác

| Nghiên cứu và phạm vi | Pipeline / bảng | MOTA | IDF1 | Cách sử dụng |
|---|---|---:|---:|---|
| Han et al., 2023; **4** test sequences | FairMOT cải tiến, Table 3 | 78,9 | 84,3 | Tham chiếu tập con; không ghép với full test 40 |
| Khan & Rishe, 2026; paper ghi UA-DETRAC-MOT test **100 sequences** | KD YOLOv10-S + OC-SORT, Table 5 | 82,23 | 88,50 | Split mô tả khác 40 test; không xếp hạng trực tiếp |
| Cùng nghiên cứu Khan & Rishe | YOLOv8n + OC-SORT, Table 6 | 83,51 | 90,20 | Minh họa tác động detector trong cùng study |

[Han et al.](https://www.mdpi.com/2071-1050/15/3/1950) nêu rõ bốn video MVI_39031/39311/40714/40771; vì vậy không dùng 48 IDS hay FPS 19,23 của họ đối chiếu count/tốc độ full test đồ án. [Khan & Rishe](https://www.mdpi.com/2072-4292/18/5/842) có IDF1 OC-SORT 88,50 cao hơn UCMC đồ án 87,744 về số học, nhưng khác detector/split/protocol. Những ví dụ này bác bỏ cách diễn giải rằng detector mạnh hoặc một tên tracker luôn bảo đảm thứ hạng cố định. Chưa đủ bằng chứng xác nhận các nghiên cứu dùng cùng IoU tracking với đồ án.

### 7.3. PR-MOTA phải được tách riêng

UA-DETRAC gốc tổng hợp tracking dọc đường precision–recall khi thay detection threshold; **PR-MOTA không phải MOTA ở một cấu hình cố định**. Xem [Wen et al., UA-DETRAC protocol, §3.2](https://arxiv.org/html/1511.04136). [STMOTR, Lei et al., 2025](https://ietresearch.onlinelibrary.wiley.com/doi/10.1049/cvi2.70052) báo cáo **39,8 PR-MOTA** trên UA-DETRAC; không đặt con số đó cạnh **82,4372 MOTA@0,7** để tính “tăng 42,6 điểm”. Không thay bằng 79,6 MOTA của họ vì đó là dataset T-MOT.

Không so FPS giữa paper và đồ án khi khác phần cứng, có/không detector, có/không feature extraction, cache và timer. Báo cáo này không xác lập một bảng SOTA đồng protocol.

### 7.4. Dữ liệu rút gọn cho một biểu đồ literature

Đối chiếu bổ sung ngày 02/12/2026 với bảng gốc; không chạy lại thực nghiệm. Biểu đồ đề xuất cho slide 91 dùng 10 pipeline dưới đây, cùng đơn vị phần trăm. Dấu — là metric không được báo cáo và **không tạo thanh biểu đồ**, không thay bằng 0.

| Detector + Tracker | Paper | HOTA | IDF1 | MOTA |
|---|---|---:|---:|---:|
| Evolving Boxes + KIOU | Wen et al. (2020) [1] | — | — | 62,10 (peak) |
| EMOT (joint detection & tracking) | Lee et al. (2021) [2] | — | — | 68,50 |
| YOLO11-m + ByteTrack | Dikilitaş & Sayar (2026) [3] | 66,40 | 78,50 | 67,10 |
| YOLO11-m + BoT-SORT | Dikilitaş & Sayar (2026) [3] | 68,10 | 79,00 | 68,40 |
| YOLO11-m + OC-SORT | Dikilitaş & Sayar (2026) [3] | 66,70 | 77,30 | 68,20 |
| YOLOv11s KD + ByteTrack | Meskova et al. (2026) [4] | — | 89,56 | 79,74 |
| YOLOv11s KD + BoT-SORT | Meskova et al. (2026) [4] | — | 89,50 | 80,94 |
| **YOLO26-L E10 + DeepSORT** | **Ours (2026)** | **77,94** | **86,10** | **81,99** |
| **YOLO26-L E10 + OC-SORT** | **Ours (2026)** | **78,26** | **86,91** | **82,49** |
| **YOLO26-L E10 + UCMCTrack** | **Ours (2026)** | **79,02** | **87,74** | **82,44** |

Nguồn gốc từng hàng literature:

- **[1] Wen et al. (2020), Table 2**, DOI [10.1016/j.cviu.2020.102907](https://doi.org/10.1016/j.cviu.2020.102907), [PDF tác giả](https://faculty.ucmerced.edu/mhyang/papers/cviu2020_detrac.pdf). EB trong §2.3.2 trích Wang et al. (2017), *Evolving Boxes for Fast Vehicle Detection*; **không phải EdgeBoxes** của Zitnick & Dollár (2014). Điểm 62,10 là MOTA tốt nhất qua các ngưỡng detection, khác PR-MOTA 21,1. Nhãn hàng trên slide ghi trực tiếp “peak MOTA”.
- **[2] Lee et al. (2021), Table 3**, [10.3390/s21196358](https://www.mdpi.com/1424-8220/21/19/6358): EMOT đạt MOTA 68,5. §4.1 nêu 40 test sequences, 56 K frames và 632 K boxes; gộp các loại xe thành một class. Paper không báo cáo HOTA/IDF1 trong bảng này.
- **[3] Dikilitaş & Sayar (2026), Table 11**, [10.3390/s26216815](https://www.mdpi.com/1424-8220/26/21/6815): 40 test sequences; chuyển score 0–1 sang %. Các khác biệt detector/protocol được mô tả ở §7.1 báo cáo này.
- **[4] Meskova et al. (2026), Table 11**, [10.3390/s26227304](https://www.mdpi.com/1424-8220/26/22/7304): cùng detector YOLOv11s được distill từ YOLOv11m-SCEM; KD là knowledge distillation. §4.1.2 mô tả 40 test sequences, khoảng 800–1660 frame/sequence; mô tả này chưa xác lập trùng toàn bộ timeline với đồ án. §4.2 nêu tracking confidence 0,7 và IoU 0,6, nhưng chưa đủ để xác nhận cùng ngưỡng evaluator, GT/ignore và aggregation với đồ án. Không tự coi là cùng protocol.

Hai pipeline Meskova có IDF1 **89,56/89,50**, cao hơn 87,74 của UCMCTrack đồ án về số học. Vì vậy không kết luận đồ án cao nhất mọi metric trong literature. Các hàng có đủ HOTA trong biểu đồ cho thấy điểm đồ án cao hơn nghiên cứu [3], nhưng không tách được tác động detector, calibration, tuning và evaluator để quy toàn bộ chênh lệch cho tracker. Đây là đối chiếu bối cảnh, không phải bảng xếp hạng SOTA đồng điều kiện.

Khan & Rishe (2026) được giữ ở §7.2 để tham khảo, **không đưa vào biểu đồ chính** vì phạm vi paper ghi 100 sequences. [You et al. (2024)](https://doi.org/10.3390/electronics13153033) không đưa vào biểu đồ này để tránh trộn mIDF1/mMOTA với combined IDF1/MOTA. Các hàng thiếu metric không được nội suy. Biểu đồ chỉ có một chú thích: “Literature comparison — evaluation protocols may differ.”

Dữ liệu CSV, PNG/SVG, HTML component và ghi chú nguồn nằm tại `outputs/presentation/multi_tracker_test_comparison/literature_single_chart/`. Bản nháp Canva đã kiểm tra có 101 component text/rectangle, 24 thanh metric và đúng hai font; người dùng đã duyệt và bản mới đã được lưu đúng slide 91 trong deck gốc. Deck giữ 96 trang; ID của các trang kết quả 86–90 và kết luận 92–96 được kiểm tra giữ nguyên.

## 8. Những biểu đồ được chọn cho slide

Dùng [Presentation Builder — phân tích dữ liệu](plugin://presentation-builder@openai-curated-remote) để kiểm tra lựa chọn chart; dùng [Canva](plugin://canva@openai-curated-remote) tạo component chỉnh sửa được. Các headline tự động được kiểm tra lại: không dùng “tỷ trọng tổng FPS” hoặc tương quan ba tracker để giải thích cơ chế. Font: **Faustina** cho tiêu đề, **Be Vietnam Pro** cho nội dung; cùng màu tracker qua mọi trang.

| Trang đã cập nhật | Biểu đồ/nội dung chính | Thông điệp |
|---:|---|---|
| 86 | HOTA combined + bảng IDF1/MOTA | UCMC dẫn HOTA/IDF1; MOTA gần như ngang OC |
| 87 | AssA và IDSW; DetA làm ngữ cảnh | Lợi thế giữ ID rõ hơn khi so DeepSORT |
| 88 | FP/FN và tổng lỗi MOTA | OC bớt FP, UCMC bớt FN; chênh MOTA chỉ 331 lỗi |
| 89 | FPS pooled + wall FPS và ngưỡng 25 | OC nhanh nhất trong phép đo CPU hiện có |
| 90 | HOTA sáu sequence được chọn minh bạch | Không có tracker thắng mọi cảnh |
| 91 (đã thay bản sửa) | Một grouped horizontal bar chart, 10 pipeline; tên detector/tracker, paper, HOTA/IDF1/MOTA và bốn DOI | Đối chiếu literature, làm nổi bật ba pipeline đồ án; không xếp hạng đồng protocol |

Không đưa cả heatmap 40×3×4 quá dày lên slide chính; không lặp lại cả chart grouped-bar và scatter cùng thông điệp DetA/AssA; không thêm radar/stability score có trọng số tự đặt; không ưu tiên chart MOTP/Frag vì khác biệt nhỏ hơn các câu chuyện trên. Bảng đủ 40 sequence vẫn nằm trong CSV nguồn để tra cứu.

## 9. Giới hạn và câu trả lời ngắn khi bảo vệ

- Một detector E10, một split test và một cấu hình frozen mỗi backend; không suy rộng sang detector, camera hay dataset khác.
- UCMCTrack được hỗ trợ calibration reviewed; OC-SORT/DeepSORT không dùng đầu vào geometry tương tự. Cần tính cả chi phí calibration khi chọn triển khai.
- DeepSORT hiện dùng feature ImageNet trên CPU; chưa thử vehicle-ReID/GPU. Không quy kết chất lượng appearance nói chung.
- Chênh HOTA không chứng minh cơ chế gây ra tăng điểm. Giảm IDSW không bảo đảm tăng IDF1; tăng MOTA không bảo đảm tăng HOTA. Diễn giải HOTA dựa trên [Luiten et al., HOTA](https://arxiv.org/abs/2009.07736).
- Không có lặp kiểm soát runtime/seed hay confidence interval; chưa tuyên bố chênh lệch có ý nghĩa thống kê. Các sequence cùng địa điểm/camera cũng không độc lập hoàn toàn.
- Test đã được xem trong lịch sử đồ án; kết quả này là báo cáo cuối của cấu hình đã khóa, không dùng để chọn cấu hình mới rồi gọi lại cùng test là kiểm chứng độc lập.
- Literature là tham chiếu có điều kiện, không phải head-to-head. Các con số thiếu HOTA/IoU/GT policy được ghi là thiếu, không tự suy ra.

**Câu trả lời đề xuất:** “Với detector E10 và protocol một lớp vehicle đã khóa, UCMCTrack đạt HOTA/IDF1 tốt nhất; OC-SORT nhanh nhất và ít FP nhất. MOTA của hai phương pháp gần như ngang nhau vì đánh đổi FP–FN. DeepSORT có coverage tốt nhưng appearance ImageNet trên CPU chưa mang lại lợi thế ID. Kết quả nghiên cứu trước chỉ dùng làm bối cảnh khi protocol chưa tương đương.”

Đã cập nhật Canva sau khi người dùng duyệt: 6 slide component nằm đúng **86–91** trong deck gốc; trang tiêu đề 86 cũ được bỏ, các trang kết luận cũ giữ nguyên ID và chuyển sang **92–96**. Tổng deck **96 trang**; đã kiểm tra lại thứ tự và nội dung đầu/cuối phần mới.
