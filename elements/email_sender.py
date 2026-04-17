import os
import smtplib
import mimetypes
import re
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from typing import Optional, Dict, Any, List, Union
from pathlib import Path

from elements.basic_element import BasicElement
from utils.features.logger import setup_logger
from utils.features.status_codes import StatusCode

logger = setup_logger(__name__)


class TemplateRenderer:
    """
    Advanced template renderer supporting variable substitution and control structures.
    Similar to Django/Flask template engines but simplified.
    """
    
    def __init__(self):
        """Initialize the template renderer."""
        self.variable_pattern = re.compile(r'\{\{([^}]+?)\}\}')
        self.if_pattern = re.compile(r'\{%\s*if\s+([^%]+?)\s*%\}(.*?)\{%\s*endif\s*%\}', re.DOTALL)
        self.for_pattern = re.compile(r'\{%\s*for\s+(\w+)\s+in\s+([^%]+?)\s*%\}(.*?)\{%\s*endfor\s*%\}', re.DOTALL)
        self.filter_pattern = re.compile(r'([^|]+)\|([^|]+)')
    
    def render(self, template: str, context: Dict[str, Any]) -> str:
        """
        Render template with context variables and control structures.
        
        Args:
            template: Template string with variables and control structures
            context: Dictionary of variables to substitute
            
        Returns:
            str: Rendered template
        """
        try:
            rendered = template
            max_iterations = 20  # Increase iterations for complex nested structures
            iteration = 0
            
            while iteration < max_iterations:
                old_rendered = rendered
                
                # Process for loops first (innermost first)
                rendered = self._process_for_loops(rendered, context)
                
                # Then process if statements
                rendered = self._process_if_statements(rendered, context)
                
                # If no changes were made, we're done with control structures
                if rendered == old_rendered:
                    break
                    
                iteration += 1
            
            # Finally process variable substitutions
            rendered = self._process_variables(rendered, context)
            
            return rendered
            
        except Exception as e:
            logger.error(f"Template rendering error: {str(e)}")
            return template  # Return original template if rendering fails
    
    def _process_variables(self, template: str, context: Dict[str, Any]) -> str:
        """Process variable substitutions like {{variable}} and {{dict.key}} with filters."""
        def replace_variable(match):
            var_expression = match.group(1).strip()
            try:
                # Check if the variable has filters
                if '|' in var_expression:
                    filter_match = self.filter_pattern.match(var_expression)
                    if filter_match:
                        variable_part = filter_match.group(1).strip()
                        filter_part = filter_match.group(2).strip()
                        
                        # Resolve the variable first
                        value = self._resolve_variable(variable_part, context)
                        
                        # Apply the filter
                        value = self._apply_filter(value, filter_part)
                    else:
                        value = self._resolve_variable(var_expression, context)
                else:
                    value = self._resolve_variable(var_expression, context)
                
                return str(value) if value is not None else ""
            except Exception as e:
                logger.warning(f"Variable resolution failed for '{var_expression}': {str(e)}")
                return match.group(0)  # Return original if resolution fails
        
        return self.variable_pattern.sub(replace_variable, template)
    
    def _process_for_loops(self, template: str, context: Dict[str, Any]) -> str:
        """Process for loops like {% for item in items %} ... {% endfor %} with proper nesting."""
        return self._process_nested_tags(template, context, 'for', 'endfor', self._handle_for_loop)
    
    def _process_if_statements(self, template: str, context: Dict[str, Any]) -> str:
        """Process if statements like {% if condition %} ... {% endif %} with proper nesting."""
        return self._process_nested_tags(template, context, 'if', 'endif', self._handle_if_statement)
    
    def _process_nested_tags(self, template: str, context: Dict[str, Any], start_tag: str, end_tag: str, handler) -> str:
        """Process nested template tags correctly using a stack-based approach."""
        result = []
        i = 0
        
        while i < len(template):
            # Look for start tag
            start_pattern = f'{{% {start_tag} '
            start_pos = template.find(start_pattern, i)
            
            if start_pos == -1:
                # No more tags, add the rest of the template
                result.append(template[i:])
                break
            
            # Add content before the tag
            result.append(template[i:start_pos])
            
            # Find the matching end tag
            tag_start = start_pos
            tag_end = template.find('%}', start_pos)
            if tag_end == -1:
                # Malformed tag, add it as is and continue
                result.append(template[start_pos:])
                break
            
            # Extract the tag content
            tag_content = template[start_pos + len(start_pattern):tag_end].strip()
            
            # Find the matching end tag using a stack
            stack = 1
            search_pos = tag_end + 2
            content_start = tag_end + 2
            content_end = -1
            
            while search_pos < len(template) and stack > 0:
                # Look for any template tag
                next_tag_start = template.find('{%', search_pos)
                if next_tag_start == -1:
                    break
                
                next_tag_end = template.find('%}', next_tag_start)
                if next_tag_end == -1:
                    break
                
                tag_full = template[next_tag_start:next_tag_end + 2]
                
                if tag_full.strip().startswith(f'{{% {start_tag} '):
                    stack += 1
                elif tag_full.strip().startswith(f'{{% {end_tag}'):
                    stack -= 1
                    if stack == 0:
                        content_end = next_tag_start
                        break
                
                search_pos = next_tag_end + 2
            
            if content_end == -1:
                # No matching end tag found, add as is
                result.append(template[start_pos:])
                break
            
            # Extract the content between tags
            content = template[content_start:content_end]
            
            # Process the tag using the handler
            processed = handler(tag_content, content, context)
            result.append(processed)
            
            # Continue after the end tag
            end_tag_end = template.find('%}', content_end)
            i = end_tag_end + 2 if end_tag_end != -1 else len(template)
        
        return ''.join(result)
    
    def _handle_for_loop(self, tag_content: str, loop_content: str, context: Dict[str, Any]) -> str:
        """Handle a for loop tag."""
        try:
            # Parse "variable in iterable"
            parts = tag_content.split(' in ', 1)
            if len(parts) != 2:
                logger.warning(f"Invalid for loop syntax: {tag_content}")
                return ""
            
            loop_var = parts[0].strip()
            iterable_expr = parts[1].strip()
            
            # Resolve the iterable
            iterable = self._resolve_variable(iterable_expr, context)
            if not iterable:
                return ""
            
            result = []
            for item in iterable:
                # Create new context with loop variable
                loop_context = context.copy()
                loop_context[loop_var] = item
                
                # Process the loop content
                rendered_content = loop_content
                
                # Process nested structures
                rendered_content = self._process_for_loops(rendered_content, loop_context)
                rendered_content = self._process_if_statements(rendered_content, loop_context)
                rendered_content = self._process_variables(rendered_content, loop_context)
                
                result.append(rendered_content)
            
            return "".join(result)
            
        except Exception as e:
            logger.warning(f"For loop processing failed: {str(e)}")
            return ""
    
    def _handle_if_statement(self, tag_content: str, if_content: str, context: Dict[str, Any]) -> str:
        """Handle an if statement tag."""
        try:
            condition = tag_content.strip()
            
            if self._evaluate_condition(condition, context):
                return if_content
            else:
                return ""
                
        except Exception as e:
            logger.warning(f"If statement processing failed: {str(e)}")
            return ""
    
    def _resolve_variable(self, var_expression: str, context: Dict[str, Any]) -> Any:
        """
        Resolve variable expression like 'user.name' or 'items.0.title'.
        
        Args:
            var_expression: Variable expression to resolve
            context: Context dictionary
            
        Returns:
            Any: Resolved value
        """
        parts = var_expression.split('.')
        value = context
        
        for part in parts:
            if isinstance(value, dict):
                value = value.get(part)
            elif isinstance(value, list) and part.isdigit():
                index = int(part)
                value = value[index] if 0 <= index < len(value) else None
            elif hasattr(value, part):
                value = getattr(value, part)
            else:
                return None
                
            if value is None:
                break
        
        return value
    
    def _evaluate_condition(self, condition: str, context: Dict[str, Any]) -> bool:
        """
        Evaluate simple conditions for if statements.
        
        Args:
            condition: Condition string to evaluate
            context: Context dictionary
            
        Returns:
            bool: True if condition is met
        """
        # Simple condition evaluation
        # Support: variable, not variable, variable == value, variable != value
        
        condition = condition.strip()
        
        # Handle 'not' conditions
        if condition.startswith('not '):
            return not self._evaluate_condition(condition[4:], context)
        
        # Handle equality conditions
        if ' == ' in condition:
            left, right = condition.split(' == ', 1)
            left_val = self._resolve_variable(left.strip(), context)
            right_val = self._resolve_variable(right.strip(), context) if right.strip() in context else right.strip().strip('"\'')
            return left_val == right_val
        
        if ' != ' in condition:
            left, right = condition.split(' != ', 1)
            left_val = self._resolve_variable(left.strip(), context)
            right_val = self._resolve_variable(right.strip(), context) if right.strip() in context else right.strip().strip('"\'')
            return left_val != right_val
        
        # Simple variable existence check
        value = self._resolve_variable(condition, context)
        return bool(value)

    def _apply_filter(self, value: Any, filter_name: str) -> Any:
        """
        Apply a filter to a value.
        
        Args:
            value: The value to filter
            filter_name: Name of the filter to apply
            
        Returns:
            Any: Filtered value
        """
        if filter_name == 'length':
            try:
                return len(value) if hasattr(value, '__len__') else 0
            except:
                return 0
        elif filter_name == 'upper':
            return str(value).upper() if value is not None else ""
        elif filter_name == 'lower':
            return str(value).lower() if value is not None else ""
        elif filter_name == 'title':
            return str(value).title() if value is not None else ""
        elif filter_name == 'strip':
            return str(value).strip() if value is not None else ""
        else:
            logger.warning(f"Unknown filter: {filter_name}")
            return value


class EmailSender(BasicElement):
    """
    Email sender element that can send HTML formatted emails or plain text emails
    with multiple file attachments using SMTP.
    """
    
    def __init__(self, app=None, _id: Optional[str] = None, description: Optional[str] = None,
                 title: Optional[str] = None, smtp_server: str = "localhost", smtp_port: int = 587,
                 username: Optional[str] = None, password: Optional[str] = None,
                 use_tls: bool = True, use_ssl: bool = False, **kwargs):
        """
        Initialize EmailSender element.
        
        Args:
            app: Parent application instance
            _id: Unique identifier for the element
            description: Element description
            title: Display title
            smtp_server: SMTP server hostname or IP address
            smtp_port: SMTP server port (587 for TLS, 465 for SSL, 25 for plain)
            username: SMTP authentication username
            password: SMTP authentication password
            use_tls: Whether to use TLS encryption (STARTTLS)
            use_ssl: Whether to use SSL encryption
            **kwargs: Additional arguments passed to BasicElement
        """
        super().__init__(
            app=app,
            _id=_id,
            description=description or "Email sender element",
            title=title or "Email Sender",
            sub_type="email_sender",
            **kwargs
        )
        
        # SMTP configuration
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.username = username
        self.password = password
        self.use_tls = use_tls
        self.use_ssl = use_ssl
        
        # Email configuration
        self.html_template_path: Optional[str] = None
        self.html_template_content: Optional[str] = None
        self.default_sender: Optional[str] = None
        self.default_subject: str = ""
        
        # Template renderer
        self.template_renderer = TemplateRenderer()
        
        # Statistics and tracking
        self.emails_sent = 0
        self.emails_failed = 0
        self.last_error: Optional[str] = None
        self.last_email_sent: Optional[str] = None
        
        # Override element properties
        self.html = "email_sender.html"
        self.img = "email.png"
        
    async def _init(self) -> int:
        """Initialize the EmailSender element."""
        try:
            # Call parent initialization
            result = await super()._init()
            if result != StatusCode.SUCCESS:
                return result
            
            # Add email-specific actions
            await self.add_action(method=self.test_connection, title="test_connection", 
                                description="Test SMTP server connection")
            await self.add_action(method=self.send_test_email, title="send_test_email", 
                                description="Send a test email")
            await self.add_action(method=self.get_email_statistics, title="get_stats", 
                                description="Get email sending statistics")
            await self.add_action(method=self.reset_statistics, title="reset_stats", 
                                description="Reset email statistics")
            
            # Set up email-specific state indicators
            await self._setup_email_state_indicators()
            
            logger.info(f"EmailSender {self.id} initialized successfully")
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to initialize EmailSender {self.id}: {str(e)}")
            return StatusCode.FAILURE
    
    async def _setup_email_state_indicators(self):
        """Set up email-specific state indicators."""
        email_indicators = [
            ("smtp_server", "SMTP Server", f"{self.smtp_server}:{self.smtp_port}"),
            ("emails_sent", "Emails Sent", self.emails_sent),
            ("emails_failed", "Emails Failed", self.emails_failed),
            ("has_template", "Has HTML Template", self.html_template_path is not None),
            ("last_error", "Last Error", self.last_error or "None"),
            ("connection_secure", "Secure Connection", self.use_tls or self.use_ssl)
        ]
        
        for _id, title, value in email_indicators:
            if _id in self.state_indicators:
                await self.update_state_indicator(_id=_id, value=value)
            else:
                await self.add_state_indicator(_id=_id, title=title, value=value)
    
    async def update(self) -> int:
        """Update email sender state indicators."""
        try:
            await self._setup_email_state_indicators()
            return await super().update()
        except Exception as e:
            logger.error(f"Failed to update EmailSender {self.id}: {str(e)}")
            return StatusCode.FAILURE
    
    async def get_live_db_data(self) -> Dict[str, Any]:
        """Get live database data attributes (extends BasicElement)."""
        result = await super().get_live_db_data()
        
        # Add email-specific data
        result.update({
            "smtp_server": self.smtp_server,
            "smtp_port": self.smtp_port,
            "use_tls": self.use_tls,
            "use_ssl": self.use_ssl,
            "has_authentication": self.username is not None,
            "html_template_path": self.html_template_path,
            "has_html_template": self.html_template_path is not None,
            "default_sender": self.default_sender,
            "default_subject": self.default_subject,
            "emails_sent": self.emails_sent,
            "emails_failed": self.emails_failed,
            "last_error": self.last_error,
            "last_email_sent": self.last_email_sent,
            "success_rate": self._calculate_success_rate()
        })
        
        return result
    
    def _calculate_success_rate(self) -> float:
        """Calculate email sending success rate."""
        total = self.emails_sent + self.emails_failed
        if total == 0:
            return 0.0
        return (self.emails_sent / total) * 100.0
    
    # Email Configuration Methods
    
    async def set_smtp_config(self, smtp_server: str, smtp_port: int = 587,
                            username: Optional[str] = None, password: Optional[str] = None,
                            use_tls: bool = True, use_ssl: bool = False) -> int:
        """
        Set SMTP server configuration.
        
        Args:
            smtp_server: SMTP server hostname or IP address
            smtp_port: SMTP server port
            username: SMTP authentication username
            password: SMTP authentication password
            use_tls: Whether to use TLS encryption
            use_ssl: Whether to use SSL encryption
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            self.smtp_server = smtp_server
            self.smtp_port = smtp_port
            self.username = username
            self.password = password
            self.use_tls = use_tls
            self.use_ssl = use_ssl
            
            await self.update()
            logger.info(f"SMTP configuration updated for {self.id}")
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to set SMTP config for {self.id}: {str(e)}")
            return StatusCode.FAILURE
    
    async def set_html_template_file(self, file_path: str) -> int:
        """
        Set up an HTML file reference for email templates.
        The HTML file should contain {{text}} tag where text content will be placed.
        
        Args:
            file_path: Path to the HTML template file
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            # Convert to Path object for better handling
            template_path = Path(file_path)
            
            # Check if file exists
            if not template_path.exists():
                raise FileNotFoundError(f"HTML template file not found: {file_path}")
            
            # Check if it's a file (not directory)
            if not template_path.is_file():
                raise ValueError(f"Path is not a file: {file_path}")
            
            # Read and validate the template content
            with open(template_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Check if template contains the required {{text}} placeholder
            if '{{text}}' not in content:
                logger.warning(f"HTML template {file_path} does not contain {{text}} placeholder")
            
            # Store template information
            self.html_template_path = str(template_path.absolute())
            self.html_template_content = content
            
            await self.update()
            logger.info(f"HTML template set for {self.id}: {self.html_template_path}")
            return StatusCode.SUCCESS
            
        except FileNotFoundError as e:
            error_msg = f"HTML template file not found: {str(e)}"
            self.last_error = error_msg
            logger.error(f"EmailSender {self.id}: {error_msg}")
            await self.update()
            return StatusCode.FAILURE
            
        except Exception as e:
            error_msg = f"Failed to set HTML template: {str(e)}"
            self.last_error = error_msg
            logger.error(f"EmailSender {self.id}: {error_msg}")
            await self.update()
            return StatusCode.FAILURE
    
    async def set_html_template_content(self, html_content: str) -> int:
        """
        Set HTML template content directly (without file).
        
        Args:
            html_content: HTML template content with {{text}} placeholder
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            # Validate content
            if not html_content or not html_content.strip():
                raise ValueError("HTML content cannot be empty")
            
            # Check if template contains the required {{text}} placeholder
            if '{{text}}' not in html_content:
                logger.warning(f"HTML template does not contain {{text}} placeholder")
            
            # Store template information
            self.html_template_path = None  # No file path since content is provided directly
            self.html_template_content = html_content
            
            await self.update()
            logger.info(f"HTML template content set for {self.id}")
            return StatusCode.SUCCESS
            
        except Exception as e:
            error_msg = f"Failed to set HTML template content: {str(e)}"
            self.last_error = error_msg
            logger.error(f"EmailSender {self.id}: {error_msg}")
            await self.update()
            return StatusCode.FAILURE
    
    def _render_html_template(self, text_content: str, context: Optional[Dict[str, Any]] = None) -> str:
        """
        Render HTML template by replacing variables with context data.
        
        Args:
            text_content: Text content to insert into template (for backward compatibility)
            context: Dictionary of variables for template rendering
            
        Returns:
            str: Rendered HTML content
        """
        if self.html_template_content is None:
            # If no template, return basic HTML wrapper
            return f"<html><body>{text_content}</body></html>"
        
        # Prepare context for rendering
        template_context = context.copy() if context else {}
        
        # Add text content for backward compatibility with {{text}} placeholder
        if 'text' not in template_context:
            template_context['text'] = text_content
        
        # Use advanced template renderer
        return self.template_renderer.render(self.html_template_content, template_context)
    
    def render_template(self, template_content: str, context: Dict[str, Any]) -> str:
        """
        Render any template content with context variables.
        
        Args:
            template_content: Template string with variables and control structures
            context: Dictionary of variables to substitute
            
        Returns:
            str: Rendered template
        """
        return self.template_renderer.render(template_content, context)
    
    # File Attachment Methods
    
    async def attach_files(self, message: MIMEMultipart, file_paths: List[Union[str, Path]]) -> int:
        """
        Attach multiple files to the email message.
        
        Args:
            message: MIMEMultipart message object to attach files to
            file_paths: List of file paths to attach
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            attached_count = 0
            
            for file_path in file_paths:
                # Convert to Path object
                path = Path(file_path)
                
                # Check if file exists
                if not path.exists():
                    logger.warning(f"Attachment file not found: {file_path}")
                    continue
                
                if not path.is_file():
                    logger.warning(f"Attachment path is not a file: {file_path}")
                    continue
                
                # Determine content type
                content_type, encoding = mimetypes.guess_type(str(path))
                if content_type is None or encoding is not None:
                    content_type = 'application/octet-stream'
                
                main_type, sub_type = content_type.split('/', 1)
                
                # Read file and create attachment
                with open(path, 'rb') as f:
                    attachment = MIMEBase(main_type, sub_type)
                    attachment.set_payload(f.read())
                
                # Encode file in ASCII characters to send by email
                encoders.encode_base64(attachment)
                
                # Add header with filename
                attachment.add_header(
                    'Content-Disposition',
                    f'attachment; filename= {path.name}'
                )
                
                # Attach the file to the message
                message.attach(attachment)
                attached_count += 1
                
                logger.debug(f"Attached file: {path.name}")
            
            if attached_count > 0:
                logger.info(f"Successfully attached {attached_count} files to email")
            
            return StatusCode.SUCCESS
            
        except Exception as e:
            error_msg = f"Failed to attach files: {str(e)}"
            self.last_error = error_msg
            logger.error(f"EmailSender {self.id}: {error_msg}")
            return StatusCode.FAILURE
    
    # Email Sending Methods
    
    async def send_email(self, to_addresses: Union[str, List[str]], subject: str, 
                        text_content: str, from_address: Optional[str] = None,
                        cc_addresses: Optional[Union[str, List[str]]] = None,
                        bcc_addresses: Optional[Union[str, List[str]]] = None,
                        attachments: Optional[List[Union[str, Path]]] = None,
                        use_html: bool = True, context: Optional[Dict[str, Any]] = None) -> int:
        """
        Send an email with optional attachments and template context.
        
        Args:
            to_addresses: Recipient email address(es)
            subject: Email subject
            text_content: Email content (will be inserted into HTML template if use_html=True)
            from_address: Sender email address (uses default if not provided)
            cc_addresses: CC recipient email address(es)
            bcc_addresses: BCC recipient email address(es)
            attachments: List of file paths to attach
            use_html: Whether to use HTML formatting (requires HTML template)
            context: Dictionary of variables for template rendering
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            # Validate inputs
            if not to_addresses:
                raise ValueError("To addresses cannot be empty")
            
            if not subject:
                raise ValueError("Subject cannot be empty")
            
            if not text_content:
                raise ValueError("Text content cannot be empty")
            
            # Normalize addresses to lists
            to_list = [to_addresses] if isinstance(to_addresses, str) else to_addresses
            cc_list = []
            if cc_addresses:
                cc_list = [cc_addresses] if isinstance(cc_addresses, str) else cc_addresses
            bcc_list = []
            if bcc_addresses:
                bcc_list = [bcc_addresses] if isinstance(bcc_addresses, str) else bcc_addresses
            
            # Use default sender if not provided
            sender = from_address or self.default_sender or self.username
            if not sender:
                raise ValueError("No sender address provided and no default sender set")
            
            # Create message
            message = MIMEMultipart()
            message['From'] = sender
            message['To'] = ', '.join(to_list)
            if cc_list:
                message['Cc'] = ', '.join(cc_list)
            message['Subject'] = subject
            
            # Add message body
            if use_html and self.html_template_content:
                # Use HTML template with context
                html_content = self._render_html_template(text_content, context)
                message.attach(MIMEText(html_content, 'html'))
                logger.debug(f"Using HTML template for email body with context: {bool(context)}")
            else:
                # Use plain text
                message.attach(MIMEText(text_content, 'plain'))
                logger.debug(f"Using plain text for email body")
            
            # Attach files if provided
            if attachments:
                attach_result = await self.attach_files(message, attachments)
                if attach_result != StatusCode.SUCCESS:
                    logger.warning(f"Some attachments failed to attach")
            
            # Send email
            send_result = await self._send_message(message, to_list + cc_list + bcc_list)
            
            if send_result == StatusCode.SUCCESS:
                self.emails_sent += 1
                self.last_email_sent = f"To: {', '.join(to_list)} | Subject: {subject}"
                logger.info(f"Email sent successfully from {self.id}")
            else:
                self.emails_failed += 1
            
            await self.update()
            return send_result
            
        except Exception as e:
            error_msg = f"Failed to send email: {str(e)}"
            self.last_error = error_msg
            self.emails_failed += 1
            logger.error(f"EmailSender {self.id}: {error_msg}")
            await self.update()
            return StatusCode.FAILURE
    
    async def _send_message(self, message: MIMEMultipart, all_recipients: List[str]) -> int:
        """
        Send the prepared email message via SMTP.
        
        Args:
            message: Prepared MIMEMultipart message
            all_recipients: List of all recipient addresses (to, cc, bcc)
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            # Create SMTP connection
            if self.use_ssl:
                server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port)
            else:
                server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            
            # Enable TLS if requested and not using SSL
            if self.use_tls and not self.use_ssl:
                server.starttls()
            
            # Login if authentication is provided
            if self.username and self.password:
                server.login(self.username, self.password)
                logger.debug(f"SMTP authentication successful")
            
            # Send email
            text = message.as_string()
            server.sendmail(message['From'], all_recipients, text)
            server.quit()
            
            logger.info(f"Email sent successfully via SMTP")
            return StatusCode.SUCCESS
            
        except smtplib.SMTPException as e:
            error_msg = f"SMTP error: {str(e)}"
            self.last_error = error_msg
            logger.error(f"EmailSender {self.id}: {error_msg}")
            return StatusCode.FAILURE
            
        except Exception as e:
            error_msg = f"Failed to send message via SMTP: {str(e)}"
            self.last_error = error_msg
            logger.error(f"EmailSender {self.id}: {error_msg}")
            return StatusCode.FAILURE
    
    # Utility Methods
    
    async def test_connection(self) -> int:
        """
        Test SMTP server connection.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            # Create SMTP connection
            if self.use_ssl:
                server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port)
            else:
                server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            
            # Enable TLS if requested and not using SSL
            if self.use_tls and not self.use_ssl:
                server.starttls()
            
            # Test login if authentication is provided
            if self.username and self.password:
                server.login(self.username, self.password)
                logger.info(f"SMTP authentication test successful for {self.id}")
            
            server.quit()
            
            self.last_error = None
            await self.update()
            logger.info(f"SMTP connection test successful for {self.id}")
            return StatusCode.SUCCESS
            
        except smtplib.SMTPException as e:
            error_msg = f"SMTP connection test failed: {str(e)}"
            self.last_error = error_msg
            logger.error(f"EmailSender {self.id}: {error_msg}")
            await self.update()
            return StatusCode.FAILURE
            
        except Exception as e:
            error_msg = f"Connection test failed: {str(e)}"
            self.last_error = error_msg
            logger.error(f"EmailSender {self.id}: {error_msg}")
            await self.update()
            return StatusCode.FAILURE
    
    async def send_test_email(self, test_recipient: Optional[str] = None) -> int:
        """
        Send a test email to verify functionality.
        
        Args:
            test_recipient: Email address to send test to (uses username if not provided)
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            recipient = test_recipient or self.username
            if not recipient:
                raise ValueError("No test recipient provided and no username configured")
            
            test_content = f"""
            This is a test email from EmailSender element.
            
            Element ID: {self.id}
            SMTP Server: {self.smtp_server}:{self.smtp_port}
            Secure Connection: {self.use_tls or self.use_ssl}
            
            If you received this email, the EmailSender is working correctly.
            """
            
            return await self.send_email(
                to_addresses=recipient,
                subject=f"Test Email from {self.id}",
                text_content=test_content.strip(),
                use_html=bool(self.html_template_content)
            )
            
        except Exception as e:
            error_msg = f"Failed to send test email: {str(e)}"
            self.last_error = error_msg
            logger.error(f"EmailSender {self.id}: {error_msg}")
            await self.update()
            return StatusCode.FAILURE
    
    async def get_email_statistics(self) -> Dict[str, Any]:
        """
        Get email sending statistics.
        
        Returns:
            Dict[str, Any]: Statistics dictionary
        """
        return {
            "emails_sent": self.emails_sent,
            "emails_failed": self.emails_failed,
            "success_rate": self._calculate_success_rate(),
            "last_error": self.last_error,
            "last_email_sent": self.last_email_sent,
            "has_html_template": self.html_template_content is not None,
            "smtp_server": f"{self.smtp_server}:{self.smtp_port}",
            "secure_connection": self.use_tls or self.use_ssl
        }
    
    async def reset_statistics(self) -> int:
        """
        Reset email sending statistics.
        
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            self.emails_sent = 0
            self.emails_failed = 0
            self.last_error = None
            self.last_email_sent = None
            
            await self.update()
            logger.info(f"Email statistics reset for {self.id}")
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to reset statistics for {self.id}: {str(e)}")
            return StatusCode.FAILURE
    
    async def set_default_sender(self, email_address: str) -> int:
        """
        Set default sender email address.
        
        Args:
            email_address: Default sender email address
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            self.default_sender = email_address
            await self.update()
            logger.info(f"Default sender set for {self.id}: {email_address}")
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to set default sender for {self.id}: {str(e)}")
            return StatusCode.FAILURE
    
    async def set_default_subject(self, subject: str) -> int:
        """
        Set default email subject.
        
        Args:
            subject: Default email subject
            
        Returns:
            int: StatusCode indicating success or failure
        """
        try:
            self.default_subject = subject
            await self.update()
            logger.info(f"Default subject set for {self.id}: {subject}")
            return StatusCode.SUCCESS
            
        except Exception as e:
            logger.error(f"Failed to set default subject for {self.id}: {str(e)}")
            return StatusCode.FAILURE 