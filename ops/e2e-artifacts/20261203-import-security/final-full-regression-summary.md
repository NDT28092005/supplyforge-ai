# Tóm tắt regression toàn bộ

- Thời điểm: 03/12/2026, 18:20 UTC.
- Lệnh: `backend/.venv/bin/python backend/manage.py test supplyforge --verbosity 0`.
- Kết quả: 628 kiểm thử đạt; 1 kiểm thử được đánh dấu bỏ qua; thời gian 70,042 giây.
- Kiểm tra môi trường: `pip check` không báo dependency hỏng.
- Hợp đồng phiên bản artefact: `scikit-learn==1.9.0`, `xgboost==3.2.0`, `shap==0.51.0`.
- Angular build đạt lúc 18:22 UTC; bundle `frontend/dist/frontend/main.js` được tạo lại sau lượt vá cuối.

Lượt này dùng cơ sở dữ liệu kiểm thử Django trong bộ nhớ và thư mục tạm. Nó
không dùng AWS, S3, Odoo, email, token thật hoặc dữ liệu merchant.
