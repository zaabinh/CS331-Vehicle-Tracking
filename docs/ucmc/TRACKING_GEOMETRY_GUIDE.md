# Calibration UCMCTrack

1. Homography ánh xạ đáy giữa bbox pixel sang mặt phẳng đường mét. Registry lưu
   `H_image_to_ground` và nghịch đảo `A_ground_to_image`.
2. Chọn 4 góc theo thứ tự vòng quanh hình chữ nhật mặt đường; nhập cả rộng và dài,
   ghi rõ số đo hoặc prior. Không suy chiều dài chỉ từ chiều rộng.
3. KRT lưu intrinsics/rotation/translation; nội bộ dùng mét, CamPara upstream dùng mm.
4. Review lưới mặt đất, horizon và contact point ở nhiều frame; kiểm tra projection/covariance hữu hạn.
5. `reviewed` đi cùng reviewer/notes/hash. Thay điểm/ma trận làm review cũ hết hiệu lực.
   Override từng sequence nếu crop/zoom/resolution khác, kể cả cùng địa điểm.
6. CMC dùng affine previous→current để bù rung, không tự suy camera mới.

Mở `notebooks/tracking/00_camera_calibration.ipynb`.
Registry E10: `configs/frozen/ucmc/registry_reviewed_h100_4f0dde18.json`.
Không ghi đè bản này khi đang hiệu chỉnh camera mới.
