# EmailSender Element

The EmailSender element is a comprehensive email sending component for the scenario_async framework that supports both HTML and plain text emails with file attachments.

## Features

### Core Functionality
- ✅ **HTML & Plain Text Emails**: Support for both formatted HTML emails and plain text
- ✅ **Template System**: HTML templates with `{{text}}` placeholder replacement
- ✅ **File Attachments**: Multiple file attachments with automatic MIME type detection
- ✅ **SMTP Configuration**: Flexible SMTP server configuration with TLS/SSL support
- ✅ **Async/Await**: Fully asynchronous implementation using modern Python patterns

### Email Providers Support
- ✅ **Gmail**: SMTP configuration for Gmail with app passwords
- ✅ **Outlook/Hotmail**: Microsoft email services support
- ✅ **Yahoo Mail**: Yahoo email services support
- ✅ **Custom SMTP**: Any SMTP server with custom configuration

### Framework Integration
- ✅ **BasicElement Inheritance**: Full integration with scenario_async framework
- ✅ **State Indicators**: Real-time monitoring of email statistics and status
- ✅ **Actions**: Built-in actions for testing, sending, and configuration
- ✅ **Live Database**: Integration with Parse database for persistence
- ✅ **Logging**: Comprehensive logging with the framework logger

## Quick Start

### 1. Basic Usage

```python
import asyncio
from elements.email_sender import EmailSender
from utils.scenario_app import ScenarioApp

async def send_email_example():
    # Create app
    app = ScenarioApp(_id="email_app")
    await app.start()
    
    # Create EmailSender
    email_sender = EmailSender(
        app=app,
        _id="my_email_sender",
        smtp_server="smtp.gmail.com",
        smtp_port=587,
        username="your_email@gmail.com",
        password="your_app_password",
        use_tls=True
    )
    
    # Initialize
    await email_sender.run_init()
    
    # Send email
    result = await email_sender.send_email(
        to_addresses="recipient@example.com",
        subject="Hello from EmailSender!",
        text_content="This is a test email from the scenario_async framework.",
        use_html=False
    )
    
    if result == StatusCode.SUCCESS:
        print("Email sent successfully!")
    else:
        print(f"Failed to send email: {email_sender.last_error}")

# Run the example
asyncio.run(send_email_example())
```

### 2. HTML Template Usage

```python
# Set HTML template from file
await email_sender.set_html_template_file("path/to/template.html")

# Or set HTML template content directly
html_template = """
<html>
<body>
    <h1>Welcome!</h1>
    <div style="padding: 20px; background-color: #f0f0f0;">
        {{text}}
    </div>
</body>
</html>
"""
await email_sender.set_html_template_content(html_template)

# Send HTML email
await email_sender.send_email(
    to_addresses="user@example.com",
    subject="HTML Email Test",
    text_content="This content will replace {{text}} in the template",
    use_html=True
)
```

### 3. File Attachments

```python
# Send email with attachments
await email_sender.send_email(
    to_addresses=["user1@example.com", "user2@example.com"],
    subject="Email with Attachments",
    text_content="Please find the attached files.",
    attachments=[
        "/path/to/document.pdf",
        "/path/to/image.jpg",
        "/path/to/data.xlsx"
    ],
    cc_addresses="manager@example.com",
    bcc_addresses="archive@example.com"
)
```

## Configuration

### SMTP Settings

```python
# Gmail Configuration
await email_sender.set_smtp_config(
    smtp_server="smtp.gmail.com",
    smtp_port=587,
    username="your_email@gmail.com",
    password="your_app_password",  # Use app password, not regular password
    use_tls=True,
    use_ssl=False
)

# Outlook Configuration
await email_sender.set_smtp_config(
    smtp_server="smtp-mail.outlook.com",
    smtp_port=587,
    use_tls=True
)

# Custom SMTP with SSL
await email_sender.set_smtp_config(
    smtp_server="mail.company.com",
    smtp_port=465,
    use_tls=False,
    use_ssl=True
)
```

### Default Settings

```python
# Set default sender
await email_sender.set_default_sender("noreply@company.com")

# Set default subject prefix
await email_sender.set_default_subject("[Company] Default Subject")
```

## State Indicators

The EmailSender provides real-time state indicators:

- **smtp_server**: Current SMTP server and port
- **emails_sent**: Number of successfully sent emails
- **emails_failed**: Number of failed email attempts
- **has_template**: Whether an HTML template is configured
- **last_error**: Last error message (if any)
- **connection_secure**: Whether connection uses TLS/SSL

```python
# Access state indicators
print(f"Emails sent: {email_sender.state_indicators['emails_sent']['value']}")
print(f"Success rate: {email_sender._calculate_success_rate()}%")
```

## Available Actions

Built-in actions available through the framework:

- **test_connection**: Test SMTP server connectivity
- **send_test_email**: Send a test email to verify functionality
- **get_stats**: Get comprehensive email statistics
- **reset_stats**: Reset email sending statistics
- **restore**: Restore element to initial state

```python
# Test connection
result = await email_sender.test_connection()

# Send test email
result = await email_sender.send_test_email("test@example.com")

# Get statistics
stats = await email_sender.get_email_statistics()
```

## HTML Template System

### Template Files

Create HTML files with `{{text}}` placeholder:

```html
<!DOCTYPE html>
<html>
<head>
    <title>Company Email</title>
    <style>
        .header { color: #007bff; }
        .content { margin: 20px; padding: 15px; }
    </style>
</head>
<body>
    <div class="header">
        <h1>📧 Company Notification</h1>
    </div>
    <div class="content">
        {{text}}
    </div>
    <footer>
        <p>This email was sent automatically.</p>
    </footer>
</body>
</html>
```

### Template Loading

```python
# Load from file
await email_sender.set_html_template_file("templates/email.html")

# Load from string
await email_sender.set_html_template_content(html_string)

# Template rendering happens automatically
rendered = email_sender._render_html_template("Your message here")
```

## Error Handling

The EmailSender provides comprehensive error handling:

```python
result = await email_sender.send_email(
    to_addresses="invalid-email",
    subject="Test",
    text_content="Test content"
)

if result != StatusCode.SUCCESS:
    print(f"Error: {email_sender.last_error}")
    
    # Check statistics
    stats = await email_sender.get_email_statistics()
    print(f"Failed emails: {stats['emails_failed']}")
    print(f"Success rate: {stats['success_rate']}")
```

## Statistics and Monitoring

### Email Statistics

```python
stats = await email_sender.get_email_statistics()
# Returns:
# {
#     "emails_sent": 15,
#     "emails_failed": 2,
#     "success_rate": 88.24,
#     "last_error": None,
#     "last_email_sent": "To: user@example.com | Subject: Test",
#     "has_html_template": True,
#     "smtp_server": "smtp.gmail.com:587",
#     "secure_connection": True
# }
```

### Live Database Data

```python
db_data = await email_sender.get_live_db_data()
# Includes all state indicators plus framework data
```

## Security Considerations

### Gmail App Passwords

For Gmail, use app passwords instead of regular passwords:

1. Enable 2-Step Verification in your Google Account
2. Generate an App Password for "Mail"
3. Use the app password in the EmailSender configuration

### SMTP Security

- Always use TLS or SSL for production environments
- Store SMTP credentials securely (environment variables, config files)
- Use dedicated email accounts for automated sending

## Testing

The EmailSender includes comprehensive tests covering:

- SMTP configuration and connection testing
- HTML template handling
- File attachment processing
- Email composition and validation
- Error handling and recovery
- Statistics tracking

Run tests:
```bash
python3 run_tests.py -p EmailSender
```

## Examples

### Example Files

- `email_sender_example.py`: Comprehensive usage demonstration
- `email_template_example.html`: Professional HTML email template
- `test_email_sender.py`: Complete test suite

### Running Examples

```bash
# Run the usage example
python3 elements/email_sender_example.py

# Run specific tests
python3 run_tests.py -p EmailSender
```

## Integration

### Framework Integration

The EmailSender integrates seamlessly with the scenario_async framework:

- Extends `BasicElement` for full framework compatibility
- Uses framework logger for consistent logging
- Implements `get_live_db_data()` for database persistence
- Provides actions and state indicators for monitoring
- Supports async/await patterns throughout

### Use Cases

- **Automated Notifications**: System alerts, user notifications
- **Report Distribution**: Scheduled report emails with attachments
- **User Communication**: Welcome emails, password resets
- **Monitoring Alerts**: Error notifications, status updates
- **Marketing Emails**: Newsletter distribution, announcements

## Requirements

- Python 3.7+
- scenario_async framework
- Standard library modules: `smtplib`, `email`, `mimetypes`, `pathlib`

## License

Part of the scenario_async framework. See framework license for details. 