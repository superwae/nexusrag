"""
Email service for sending invitation and authentication emails using SendGrid
"""
import os
from typing import Tuple, Optional
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail, Email, To, Content


class EmailService:
    """Service for sending emails via SendGrid"""
    
    def __init__(self):
        # Support both SENDGRID_API_KEY and EMAIL_SERVICE_KEY for backwards compatibility
        sendgrid_key = os.getenv('SENDGRID_API_KEY')
        email_service_key = os.getenv('EMAIL_SERVICE_KEY')
        
        if sendgrid_key:
            self.api_key = sendgrid_key
            print(f"📧 Email Service: Using SENDGRID_API_KEY (key starts with: {sendgrid_key[:10]}...)")
        elif email_service_key:
            self.api_key = email_service_key
            print(f"📧 Email Service: Using EMAIL_SERVICE_KEY (key starts with: {email_service_key[:10]}...)")
        else:
            self.api_key = None
            print("⚠️  Email Service: No API key found (checked SENDGRID_API_KEY and EMAIL_SERVICE_KEY)")
        
        self.from_email = os.getenv('EMAIL_FROM_ADDRESS', 'noreply@lynxai.ai')
        self.from_name = os.getenv('EMAIL_FROM_NAME', 'LynxAI')
        self.frontend_url = os.getenv('FRONTEND_URL', 'http://localhost:3000')
        
        print(f"📧 Email Service: FROM address: {self.from_email}")
        print(f"📧 Email Service: FROM name: {self.from_name}")
        print(f"📧 Email Service: Frontend URL: {self.frontend_url}")
        
        # Check if SendGrid is configured
        self.is_configured = bool(self.api_key and self.api_key != 'placeholder_email_service_key')
        
        if self.is_configured:
            self.client = SendGridAPIClient(self.api_key)
            print("✅ Email Service: SendGrid client initialized successfully")
        else:
            self.client = None
            print("⚠️  SendGrid not configured. Emails will not be sent.")
    
    def send_invitation_email(self, to_email: str, invitation_token: str, invited_by: str) -> Tuple[bool, Optional[str]]:
        """
        Send invitation email to a new user
        
        Args:
            to_email: Recipient email address
            invitation_token: The invitation token
            invited_by: Username of the admin who sent the invitation
        
        Returns:
            Tuple of (success boolean, error message)
        """
        if not self.is_configured:
            print(f"📧 [DEV MODE] Would send invitation email to {to_email}")
            print(f"   Token: {invitation_token}")
            return False, "SendGrid not configured (development mode)"
        
        try:
            # Build invitation URL
            frontend_url = self.frontend_url
            if not frontend_url.endswith('/'):
                frontend_url += '/'
            invitation_url = f"{frontend_url}auth/register?token={invitation_token}"
            
            # Create email content
            subject = "Welcome to LynxAI - Your Invitation Awaits"
            
            html_content = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <style>
                    body {{
                        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
                        line-height: 1.6;
                        color: #1f2937;
                        margin: 0;
                        padding: 0;
                        background-color: #f3f4f6;
                    }}
                    .wrapper {{
                        background-color: #f3f4f6;
                        padding: 40px 20px;
                    }}
                    .container {{
                        max-width: 600px;
                        margin: 0 auto;
                        background: white;
                        border-radius: 16px;
                        overflow: hidden;
                        box-shadow: 0 4px 6px rgba(139, 92, 246, 0.1), 0 10px 20px rgba(139, 92, 246, 0.05);
                    }}
                    .header {{
                        background: linear-gradient(135deg, #8b5cf6 0%, #7c3aed 50%, #14b8a6 100%);
                        padding: 40px 30px;
                        text-align: center;
                    }}
                    .header h1 {{
                        color: white;
                        margin: 0;
                        font-size: 32px;
                        font-weight: 700;
                        letter-spacing: -0.5px;
                    }}
                    .header p {{
                        color: rgba(255, 255, 255, 0.9);
                        margin: 10px 0 0;
                        font-size: 16px;
                    }}
                    .logo {{
                        width: 80px;
                        height: 80px;
                        margin: 0 auto 20px;
                        background: white;
                        border-radius: 16px;
                        display: flex;
                        align-items: center;
                        justify-content: center;
                        font-size: 40px;
                    }}
                    .content {{
                        padding: 40px 30px;
                        background: white;
                    }}
                    .content h2 {{
                        color: #1f2937;
                        font-size: 24px;
                        margin: 0 0 20px;
                        font-weight: 600;
                    }}
                    .content p {{
                        color: #4b5563;
                        font-size: 16px;
                        margin: 0 0 20px;
                        line-height: 1.7;
                    }}
                    .button-wrapper {{
                        text-align: center;
                        margin: 35px 0;
                    }}
                    .button {{
                        display: inline-block;
                        padding: 16px 40px;
                        background: linear-gradient(135deg, #8b5cf6 0%, #7c3aed 100%);
                        color: white;
                        text-decoration: none;
                        border-radius: 10px;
                        font-weight: 600;
                        font-size: 16px;
                        box-shadow: 0 4px 14px 0 rgba(139, 92, 246, 0.3);
                        transition: all 0.3s ease;
                    }}
                    .button:hover {{
                        background: linear-gradient(135deg, #7c3aed 0%, #6d28d9 100%);
                        box-shadow: 0 6px 20px 0 rgba(139, 92, 246, 0.4);
                    }}
                    .note {{
                        background: linear-gradient(135deg, #f3e8ff 0%, #e0f2fe 100%);
                        border-left: 4px solid #8b5cf6;
                        padding: 16px 20px;
                        margin: 25px 0;
                        border-radius: 8px;
                    }}
                    .note strong {{
                        color: #7c3aed;
                        font-weight: 600;
                    }}
                    .features {{
                        margin: 30px 0;
                        padding: 25px;
                        background: #fafafa;
                        border-radius: 12px;
                    }}
                    .features h3 {{
                        color: #1f2937;
                        font-size: 18px;
                        margin: 0 0 15px;
                        font-weight: 600;
                    }}
                    .feature-item {{
                        display: flex;
                        align-items: center;
                        margin: 12px 0;
                    }}
                    .feature-icon {{
                        width: 24px;
                        height: 24px;
                        background: linear-gradient(135deg, #8b5cf6 0%, #14b8a6 100%);
                        border-radius: 50%;
                        display: flex;
                        align-items: center;
                        justify-content: center;
                        margin-right: 12px;
                        color: white;
                        font-size: 14px;
                        flex-shrink: 0;
                    }}
                    .footer {{
                        padding: 30px;
                        text-align: center;
                        background: #fafafa;
                        border-top: 1px solid #e5e7eb;
                    }}
                    .footer p {{
                        color: #6b7280;
                        font-size: 14px;
                        margin: 5px 0;
                    }}
                    .footer a {{
                        color: #8b5cf6;
                        text-decoration: none;
                        font-weight: 500;
                    }}
                    .footer a:hover {{
                        text-decoration: underline;
                    }}
                    .social-links {{
                        margin: 20px 0;
                    }}
                    .social-links a {{
                        display: inline-block;
                        margin: 0 10px;
                        color: #8b5cf6;
                    }}
                    .url-box {{
                        background: #f9fafb;
                        border: 1px solid #e5e7eb;
                        border-radius: 8px;
                        padding: 12px;
                        margin: 20px 0;
                        word-break: break-all;
                        font-family: monospace;
                        font-size: 14px;
                        color: #6b7280;
                    }}
                </style>
            </head>
            <body>
                <div class="wrapper">
                    <div class="container">
                        <div class="header">
                            <div class="logo">🚀</div>
                            <h1>LynxAI</h1>
                            <p>Intelligent Knowledge Platform</p>
                        </div>
                        <div class="content">
                            <h2>Welcome to LynxAI!</h2>
                            
                            <p>Hi there,</p>
                            
                            <p>Great news! <strong>{invited_by}</strong> has invited you to join LynxAI, our cutting-edge intelligent knowledge platform that transforms how teams access and utilize information.</p>
                            
                            <div class="features">
                                <h3>What awaits you:</h3>
                                <div class="feature-item">
                                    <div class="feature-icon">✨</div>
                                    <span>AI-powered intelligent search across all your documents</span>
                                </div>
                                <div class="feature-item">
                                    <div class="feature-icon">🔍</div>
                                    <span>Instant answers from your knowledge base</span>
                                </div>
                                <div class="feature-item">
                                    <div class="feature-icon">📚</div>
                                    <span>Seamless document management and retrieval</span>
                                </div>
                                <div class="feature-item">
                                    <div class="feature-icon">🤝</div>
                                    <span>Collaborative knowledge sharing</span>
                                </div>
                            </div>
                            
                            <div class="button-wrapper">
                                <a href="{invitation_url}" class="button">Accept Invitation & Get Started</a>
                            </div>
                            
                            <div class="note">
                                <strong>Important:</strong> This exclusive invitation expires in 7 days. Don't miss out on joining our platform!
                            </div>
                            
                            <p>If the button above doesn't work, you can copy and paste this link into your browser:</p>
                            <div class="url-box">{invitation_url}</div>
                            
                            <p style="color: #9ca3af; font-size: 14px; margin-top: 30px;">If you didn't expect this invitation or don't know {invited_by}, you can safely ignore this email. No account will be created without your confirmation.</p>
                        </div>
                        <div class="footer">
                            <p><strong>LynxAI</strong> - Intelligent Knowledge Platform</p>
                            <p>© 2024 LynxAI. All rights reserved.</p>
                            <p style="margin-top: 15px;">
                                <a href="#">Privacy Policy</a> • 
                                <a href="#">Terms of Service</a> • 
                                <a href="#">Support</a>
                            </p>
                            <p style="color: #9ca3af; font-size: 12px; margin-top: 20px;">
                                This is an automated message from LynxAI. Please do not reply to this email.
                            </p>
                        </div>
                    </div>
                </div>
            </body>
            </html>
            """
            
            # Plain text version
            text_content = f"""
Welcome to LynxAI - Your Invitation Awaits!

Hi there,

Great news! {invited_by} has invited you to join LynxAI, our cutting-edge intelligent knowledge platform.

What awaits you:
• AI-powered intelligent search across all your documents
• Instant answers from your knowledge base
• Seamless document management and retrieval
• Collaborative knowledge sharing

Click this link to accept your invitation and get started:
{invitation_url}

Important: This exclusive invitation expires in 7 days.

If you didn't expect this invitation or don't know {invited_by}, you can safely ignore this email.

Best regards,
The LynxAI Team

---
© 2024 LynxAI. All rights reserved.
This is an automated message. Please do not reply.
            """
            
            # Create message
            message = Mail(
                from_email=Email(self.from_email, self.from_name),
                to_emails=To(to_email),
                subject=subject,
                plain_text_content=Content("text/plain", text_content),
                html_content=Content("text/html", html_content)
            )
            
            # Send email
            print(f"📧 Attempting to send invitation email to: {to_email}")
            print(f"📧 Using FROM: {self.from_email} ({self.from_name})")
            print(f"📧 API Key (first 10 chars): {self.api_key[:10]}...")
            
            response = self.client.send(message)
            
            print(f"📧 SendGrid Response Status: {response.status_code}")
            print(f"📧 SendGrid Response Headers: {dict(response.headers)}")
            if hasattr(response, 'body') and response.body:
                print(f"📧 SendGrid Response Body: {response.body}")
            
            if response.status_code >= 200 and response.status_code < 300:
                print(f"✅ Invitation email sent successfully to {to_email}")
                return True, None
            else:
                error_msg = f"SendGrid returned status code {response.status_code}"
                print(f"❌ Failed to send invitation email: {error_msg}")
                return False, error_msg
                
        except Exception as e:
            error_msg = str(e)
            print(f"❌ Error sending invitation email: {error_msg}")
            import traceback
            traceback.print_exc()
            return False, error_msg
    
    def send_password_reset_email(self, to_email: str, reset_token: str, username: str) -> Tuple[bool, Optional[str]]:
        """
        Send password reset email
        
        Args:
            to_email: Recipient email address
            reset_token: The password reset token
            username: Username of the user requesting reset
        
        Returns:
            Tuple of (success boolean, error message)
        """
        if not self.is_configured:
            print(f"📧 [DEV MODE] Would send password reset email to {to_email}")
            print(f"   Token: {reset_token}")
            return False, "SendGrid not configured (development mode)"
        
        try:
            # Build reset URL
            frontend_url = self.frontend_url
            if not frontend_url.endswith('/'):
                frontend_url += '/'
            reset_url = f"{frontend_url}auth/reset-password?token={reset_token}"
            
            # Create email content
            subject = "Reset Your LynxAI Password"
            
            html_content = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <style>
                    body {{
                        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
                        line-height: 1.6;
                        color: #1f2937;
                        margin: 0;
                        padding: 0;
                        background-color: #f3f4f6;
                    }}
                    .wrapper {{
                        background-color: #f3f4f6;
                        padding: 40px 20px;
                    }}
                    .container {{
                        max-width: 600px;
                        margin: 0 auto;
                        background: white;
                        border-radius: 16px;
                        overflow: hidden;
                        box-shadow: 0 4px 6px rgba(139, 92, 246, 0.1), 0 10px 20px rgba(139, 92, 246, 0.05);
                    }}
                    .header {{
                        background: linear-gradient(135deg, #8b5cf6 0%, #7c3aed 50%, #14b8a6 100%);
                        padding: 40px 30px;
                        text-align: center;
                    }}
                    .header h1 {{
                        color: white;
                        margin: 0;
                        font-size: 32px;
                        font-weight: 700;
                        letter-spacing: -0.5px;
                    }}
                    .logo {{
                        width: 80px;
                        height: 80px;
                        margin: 0 auto 20px;
                        background: white;
                        border-radius: 16px;
                        display: flex;
                        align-items: center;
                        justify-content: center;
                        font-size: 40px;
                    }}
                    .content {{
                        padding: 40px 30px;
                        background: white;
                    }}
                    .content h2 {{
                        color: #1f2937;
                        font-size: 24px;
                        margin: 0 0 20px;
                        font-weight: 600;
                    }}
                    .content p {{
                        color: #4b5563;
                        font-size: 16px;
                        margin: 0 0 20px;
                        line-height: 1.7;
                    }}
                    .button-wrapper {{
                        text-align: center;
                        margin: 35px 0;
                    }}
                    .button {{
                        display: inline-block;
                        padding: 16px 40px;
                        background: linear-gradient(135deg, #8b5cf6 0%, #7c3aed 100%);
                        color: white;
                        text-decoration: none;
                        border-radius: 10px;
                        font-weight: 600;
                        font-size: 16px;
                        box-shadow: 0 4px 14px 0 rgba(139, 92, 246, 0.3);
                    }}
                    .warning {{
                        background: linear-gradient(135deg, #fef3c7 0%, #fee2e2 100%);
                        border-left: 4px solid #f59e0b;
                        padding: 16px 20px;
                        margin: 25px 0;
                        border-radius: 8px;
                    }}
                    .warning strong {{
                        color: #d97706;
                        font-weight: 600;
                    }}
                    .security-tips {{
                        margin: 30px 0;
                        padding: 25px;
                        background: #fafafa;
                        border-radius: 12px;
                    }}
                    .security-tips h3 {{
                        color: #1f2937;
                        font-size: 18px;
                        margin: 0 0 15px;
                        font-weight: 600;
                    }}
                    .tip-item {{
                        display: flex;
                        align-items: center;
                        margin: 12px 0;
                    }}
                    .tip-icon {{
                        width: 24px;
                        height: 24px;
                        background: linear-gradient(135deg, #8b5cf6 0%, #14b8a6 100%);
                        border-radius: 50%;
                        display: flex;
                        align-items: center;
                        justify-content: center;
                        margin-right: 12px;
                        color: white;
                        font-size: 14px;
                        flex-shrink: 0;
                    }}
                    .footer {{
                        padding: 30px;
                        text-align: center;
                        background: #fafafa;
                        border-top: 1px solid #e5e7eb;
                    }}
                    .footer p {{
                        color: #6b7280;
                        font-size: 14px;
                        margin: 5px 0;
                    }}
                    .url-box {{
                        background: #f9fafb;
                        border: 1px solid #e5e7eb;
                        border-radius: 8px;
                        padding: 12px;
                        margin: 20px 0;
                        word-break: break-all;
                        font-family: monospace;
                        font-size: 14px;
                        color: #6b7280;
                    }}
                </style>
            </head>
            <body>
                <div class="wrapper">
                    <div class="container">
                        <div class="header">
                            <div class="logo">🔐</div>
                            <h1>Password Reset</h1>
                        </div>
                        <div class="content">
                            <h2>Hi {username},</h2>
                            
                            <p>We received a request to reset your password for your LynxAI account. Click the button below to create a new password:</p>
                            
                            <div class="button-wrapper">
                                <a href="{reset_url}" class="button">Reset Your Password</a>
                            </div>
                            
                            <div class="warning">
                                <strong>Security Notice:</strong> This link will expire in 1 hour for your protection. If you didn't request this password reset, please ignore this email and your password will remain unchanged.
                            </div>
                            
                            <div class="security-tips">
                                <h3>Security Tips:</h3>
                                <div class="tip-item">
                                    <div class="tip-icon">🔒</div>
                                    <span>Choose a strong, unique password</span>
                                </div>
                                <div class="tip-item">
                                    <div class="tip-icon">📱</div>
                                    <span>Consider enabling two-factor authentication</span>
                                </div>
                                <div class="tip-item">
                                    <div class="tip-icon">🚫</div>
                                    <span>Never share your password with anyone</span>
                                </div>
                            </div>
                            
                            <p>If the button above doesn't work, copy and paste this link into your browser:</p>
                            <div class="url-box">{reset_url}</div>
                            
                            <p style="color: #9ca3af; font-size: 14px; margin-top: 30px;">For security reasons, this link will expire in 1 hour. If you need to reset your password after that, please request a new reset link.</p>
                        </div>
                        <div class="footer">
                            <p><strong>LynxAI</strong> - Intelligent Knowledge Platform</p>
                            <p>© 2024 LynxAI. All rights reserved.</p>
                            <p style="color: #9ca3af; font-size: 12px; margin-top: 20px;">
                                This is an automated security message from LynxAI. Please do not reply to this email.
                            </p>
                        </div>
                    </div>
                </div>
            </body>
            </html>
            """
            
            # Plain text version
            text_content = f"""
Password Reset Request - LynxAI

Hi {username},

We received a request to reset your password for your LynxAI account.

Click this link to create a new password:
{reset_url}

Security Notice: This link will expire in 1 hour for your protection.

If you didn't request this password reset, please ignore this email and your password will remain unchanged.

Security Tips:
• Choose a strong, unique password
• Consider enabling two-factor authentication
• Never share your password with anyone

Best regards,
The LynxAI Team

---
© 2024 LynxAI. All rights reserved.
This is an automated security message. Please do not reply.
            """
            
            # Create message
            message = Mail(
                from_email=Email(self.from_email, self.from_name),
                to_emails=To(to_email),
                subject=subject,
                plain_text_content=Content("text/plain", text_content),
                html_content=Content("text/html", html_content)
            )
            
            # Send email
            print(f"📧 Attempting to send password reset email to: {to_email}")
            response = self.client.send(message)
            
            if response.status_code >= 200 and response.status_code < 300:
                print(f"✅ Password reset email sent successfully to {to_email}")
                return True, None
            else:
                error_msg = f"SendGrid returned status code {response.status_code}"
                print(f"❌ Failed to send password reset email: {error_msg}")
                return False, error_msg
                
        except Exception as e:
            error_msg = str(e)
            print(f"❌ Error sending password reset email: {error_msg}")
            return False, error_msg


# Singleton instance
_email_service = None

def get_email_service() -> EmailService:
    """Get or create the email service singleton"""
    global _email_service
    if _email_service is None:
        _email_service = EmailService()
    return _email_service