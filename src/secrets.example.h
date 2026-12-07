#pragma once
// Copie este arquivo para secrets.h e preencha suas credenciais de WiFi.
// O secrets.h é ignorado pelo git, então suas credenciais nunca são commitadas.
static const char* WIFI_SSID = "YOUR_WIFI_SSID";
static const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";

// Autenticação para os endpoints do painel que alteram estado (/ban, /addblock,
// /upload, /update, /setupdate, /forgetwifi) e para o OTA pela rede (ArduinoOTA).
// Eles costumavam ficar abertos para qualquer um que alcançasse o dispositivo na
// LAN — escolha valores reais aqui, de preferência diferentes da sua senha do WiFi.
static const char* WEB_USER = "admin";
static const char* WEB_PASS = "CHANGE_ME_WEB_PASSWORD";
static const char* OTA_PASS = "CHANGE_ME_OTA_PASSWORD";
