# هسته API دبیر

## اجرای محلی

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

مستندات API در `/api/docs`، بررسی سلامت در `/api/v1/health` و بررسی اتصال پایگاه داده در `/api/v1/ready` در دسترس است.

## پایگاه داده
برای توسعه می‌توان از SQLite پیش‌فرض استفاده کرد؛ محیط سازمانی باید PostgreSQL داشته باشد. ساخت جدول‌ها در محیط عملیاتی به migration نسخه‌بندی‌شده سپرده می‌شود و برنامه هنگام startup به‌صورت خودکار schema را تغییر نمی‌دهد.

## وضعیت امنیتی
این commit فقط پایه API و مدل دامنه را ایجاد می‌کند. احراز هویت، کنترل دسترسی اجرایی، محدودیت نرخ و عملیات نوشتن هنوز پیاده‌سازی نشده‌اند؛ بنابراین API را در معرض اینترنت یا داده سازمانی قرار ندهید.
