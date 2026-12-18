CREATE DATABASE IF NOT EXISTS invoice_automation
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'invoice_user'@'localhost' IDENTIFIED BY 'change-this-password';
GRANT ALL PRIVILEGES ON invoice_automation.* TO 'invoice_user'@'localhost';
FLUSH PRIVILEGES;
