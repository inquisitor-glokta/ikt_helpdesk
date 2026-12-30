$v = "https://cdn.jsdelivr.net/npm"
New-Item -ItemType Directory -Force static\css\fonts, static\js | Out-Null
iwr "$v/bootstrap@5.3.3/dist/css/bootstrap.min.css" -OutFile static\css\bootstrap.min.css
iwr "$v/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js" -OutFile static\js\bootstrap.bundle.min.js
iwr "$v/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css" -OutFile static\css\bootstrap-icons.min.css
iwr "$v/bootstrap-icons@1.11.3/font/fonts/bootstrap-icons.woff2" -OutFile static\css\fonts\bootstrap-icons.woff2
iwr "$v/bootstrap-icons@1.11.3/font/fonts/bootstrap-icons.woff" -OutFile static\css\fonts\bootstrap-icons.woff
iwr "$v/chart.js@4.4.3/dist/chart.umd.js" -OutFile static\js\chart.umd.min.js