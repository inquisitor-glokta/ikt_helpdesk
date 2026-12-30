FAJLOVI KOJE MORATE RUCNO PREUZETI (jednom, na racunaru sa internetom)

1) Bootstrap 5.3 (mora 5.3.x zbog tamnog rezima)  - getbootstrap.com -> Download -> "Compiled CSS and JS"
     css/bootstrap.min.css        ->  static/css/bootstrap.min.css
     js/bootstrap.bundle.min.js   ->  static/js/bootstrap.bundle.min.js

2) Bootstrap Icons - icons.getbootstrap.com -> Download (ZIP), folder "font":
     bootstrap-icons.min.css      ->  static/css/bootstrap-icons.min.css
     fonts/bootstrap-icons.woff   ->  static/css/fonts/bootstrap-icons.woff
     fonts/bootstrap-icons.woff2  ->  static/css/fonts/bootstrap-icons.woff2

3) Chart.js (za grafikone) - npm paket "chart.js", fajl dist/chart.umd.min.js
   (ili sa github.com/chartjs/Chart.js/releases):
     chart.umd.min.js             ->  static/js/chart.umd.min.js
   Bez ovog fajla sve radi, samo se grafikoni ne prikazuju.

4) (Opciono) Font za PDF radni nalog sa srpskim slovima (c, c, s, z, dj):
   Windows Server ima Arial i bice automatski koriscen.
   Ako zelite svoj font, stavite DejaVuSans.ttf i DejaVuSans-Bold.ttf u static/fonts/.
