# Copy into the plainid-harness-idp Terraform folder, replace bank.example.com, then terraform apply.
ui_callback_urls = [
  "http://localhost:5173/callback",   # npm run dev
  "http://localhost:8080/callback",   # kubectl port-forward to the Istio gateway
  "https://bank.example.com/callback",
]
ui_logout_urls = [
  "http://localhost:5173/",
  "http://localhost:8080/",
  "https://bank.example.com/",
]
# One client-credentials identity per Kestrel Bank service.
services = ["accounts-svc", "customers-svc", "payments-svc", "reporting-svc"]
