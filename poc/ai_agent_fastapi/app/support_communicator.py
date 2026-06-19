"""
Enterprise-Grade Support Communication Agent for PARIVESH
Generates professional, customer-friendly ticket updates throughout lifecycle.
Supports: WhatsApp, Email, Support Portal
"""

from enum import Enum
from typing import Optional, Dict, List, Any
from dataclasses import dataclass
from datetime import datetime


class TicketStatus(str, Enum):
    """Ticket lifecycle states"""
    OPEN = "Open"
    UNDER_REVIEW = "Under Review"
    IN_PROGRESS = "In Progress"
    WAITING_CUSTOMER = "Waiting for Customer"
    ESCALATED = "Escalated"
    RESOLVED = "Resolved"
    CLOSED = "Closed"
    REOPENED = "Reopened"


class Priority(str, Enum):
    """Priority levels"""
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class EscalationLevel(str, Enum):
    """Support escalation tiers"""
    L1_AI = "L1 - AI Agent"
    L2_SPECIALIST = "L2 - Specialist"
    L3_EXPERT = "L3 - Expert"
    MANAGEMENT = "Management"


class Channel(str, Enum):
    """Communication channels"""
    WHATSAPP = "WhatsApp"
    EMAIL = "Email"
    PORTAL = "Support Portal"


@dataclass
class TicketContext:
    """Input context for message generation"""
    ticket_id: str
    ticket_status: TicketStatus
    ticket_category: str
    priority: Priority
    escalation_level: EscalationLevel
    issue_summary: str
    resolution_summary: Optional[str] = None
    expected_resolution_time: Optional[str] = None
    confidence_score: Optional[float] = None
    user_name: str = "Valued Customer"
    channel: Channel = Channel.WHATSAPP
    additional_details: Optional[Dict[str, Any]] = None
    required_details: Optional[List[str]] = None


@dataclass
class TicketMessage:
    """Output message structure"""
    customer_message: str
    internal_note: str
    timeline_entry: str
    suggested_action: str
    message_timestamp: str = None

    def __post_init__(self):
        if self.message_timestamp is None:
            self.message_timestamp = datetime.now().isoformat()


class SupportCommunicator:
    """Generate professional support messages across all channels"""

    # Status icons for visual clarity
    STATUS_ICONS = {
        TicketStatus.OPEN: "🎫",
        TicketStatus.UNDER_REVIEW: "🔍",
        TicketStatus.IN_PROGRESS: "⚙️",
        TicketStatus.WAITING_CUSTOMER: "⏳",
        TicketStatus.ESCALATED: "⬆️",
        TicketStatus.RESOLVED: "✅",
        TicketStatus.CLOSED: "🔒",
        TicketStatus.REOPENED: "🔄",
    }

    # Priority colors/indicators (for structured data)
    PRIORITY_INDICATORS = {
        Priority.CRITICAL: "🚨",
        Priority.HIGH: "⚠️",
        Priority.MEDIUM: "ℹ️",
        Priority.LOW: "💡",
    }

    @staticmethod
    def generate(context: TicketContext) -> TicketMessage:
        """
        Generate complete message set based on ticket context.
        
        Args:
            context: TicketContext with all ticket details
            
        Returns:
            TicketMessage with customer message, internal note, timeline, and next action
        """
        communicator = SupportCommunicator()
        
        # Route to appropriate handler based on status
        if context.ticket_status == TicketStatus.OPEN:
            return communicator._generate_open_status(context)
        elif context.ticket_status == TicketStatus.UNDER_REVIEW:
            return communicator._generate_under_review(context)
        elif context.ticket_status == TicketStatus.IN_PROGRESS:
            return communicator._generate_in_progress(context)
        elif context.ticket_status == TicketStatus.WAITING_CUSTOMER:
            return communicator._generate_waiting_customer(context)
        elif context.ticket_status == TicketStatus.ESCALATED:
            return communicator._generate_escalated(context)
        elif context.ticket_status == TicketStatus.RESOLVED:
            return communicator._generate_resolved(context)
        elif context.ticket_status == TicketStatus.CLOSED:
            return communicator._generate_closed(context)
        elif context.ticket_status == TicketStatus.REOPENED:
            return communicator._generate_reopened(context)
        else:
            return communicator._generate_generic(context)

    @staticmethod
    def _format_for_channel(text: str, channel: Channel, use_emojis: bool = True) -> str:
        """Format message based on channel requirements"""
        if channel == Channel.EMAIL:
            # Email: remove excessive line breaks, keep structure
            return text.replace("\n\n\n", "\n\n")
        elif channel == Channel.PORTAL:
            # Portal: HTML-friendly, preserve formatting
            return text
        else:  # WhatsApp
            # WhatsApp: use line breaks and emojis, keep concise
            return text

    def _generate_open_status(self, context: TicketContext) -> TicketMessage:
        """Initial ticket registration"""
        icon = self.STATUS_ICONS[TicketStatus.OPEN]
        priority_icon = self.PRIORITY_INDICATORS[context.priority]
        
        customer_msg = f"""{icon} Ticket Registered

Hi {context.user_name}!

Your request has been successfully registered with us.

Ticket ID: {context.ticket_id}
Category: {context.ticket_category}
Priority: {context.priority.value}

Issue Summary:
{context.issue_summary}

Our AI support agent is now analyzing your request. We will provide updates as we make progress.

Expected First Response: Within 1 hour

Thank you for reaching out to PARIVESH Support!"""

        internal_note = f"""[SYSTEM] Ticket {context.ticket_id} opened
- Customer: {context.user_name}
- Category: {context.ticket_category}
- Priority: {context.priority.value}
- Issue: {context.issue_summary}
- Channel: {context.channel.value}
- Initial Status: OPEN
- Assignment: L1 AI Agent for initial analysis
- Action: Begin automated issue analysis"""

        timeline_entry = f"[{datetime.now().isoformat()}] TICKET_CREATED - Initial registration by customer via {context.channel.value}"

        suggested_action = "Initiate automated AI analysis. Classify issue category. Extract key details for knowledge base matching."

        return TicketMessage(
            customer_message=self._format_for_channel(customer_msg, context.channel),
            internal_note=internal_note,
            timeline_entry=timeline_entry,
            suggested_action=suggested_action
        )

    def _generate_under_review(self, context: TicketContext) -> TicketMessage:
        """AI analysis in progress"""
        icon = self.STATUS_ICONS[TicketStatus.UNDER_REVIEW]
        confidence_pct = f"{int(context.confidence_score * 100)}%" if context.confidence_score else "N/A"
        
        customer_msg = f"""{icon} Investigation In Progress

Hi {context.user_name},

Thank you for your patience. Our support team is actively reviewing your request.

Ticket ID: {context.ticket_id}
Current Status: Under Review
Priority: {context.priority.value}

What We're Doing:
✓ Analyzing your issue in detail
✓ Checking our knowledge base for similar cases
✓ Gathering relevant information

AI Confidence Score: {confidence_pct}

We will provide further updates as soon as we have more information.

Estimated Response Time: {context.expected_resolution_time or 'Within 24 hours'}"""

        internal_note = f"""[AI ANALYSIS] Ticket {context.ticket_id} under automated review
- Confidence Score: {confidence_pct}
- Category Matched: {context.ticket_category}
- Analysis Status: IN_PROGRESS
- Additional Details Needed: {', '.join(context.required_details) if context.required_details else 'None'}
- Next Review: 30 minutes"""

        timeline_entry = f"[{datetime.now().isoformat()}] ANALYSIS_STARTED - AI agent began automated analysis"

        suggested_action = "Continue AI analysis. If confidence < 70%, flag for human review. Check if additional customer details are needed."

        return TicketMessage(
            customer_message=self._format_for_channel(customer_msg, context.channel),
            internal_note=internal_note,
            timeline_entry=timeline_entry,
            suggested_action=suggested_action
        )

    def _generate_in_progress(self, context: TicketContext) -> TicketMessage:
        """Active resolution in progress"""
        icon = self.STATUS_ICONS[TicketStatus.IN_PROGRESS]
        
        customer_msg = f"""⚙️ Working on Your Request

Hi {context.user_name},

Great news! Your issue is now being actively worked on by our support team.

Ticket ID: {context.ticket_id}
Status: In Progress
Priority: {context.priority.value}
Assigned Team: {context.escalation_level.value}

What's Happening:
• Our specialists are implementing the solution
• We're testing the fix to ensure it works for your case
• Expected resolution within {context.expected_resolution_time or '4-6 hours'}

We will notify you as soon as the issue is resolved.

Thank you for your patience!"""

        internal_note = f"""[IN_PROGRESS] Ticket {context.ticket_id} active resolution
- Escalation Level: {context.escalation_level.value}
- Assigned Agent: System
- Work Status: ACTIVE
- Expected Completion: {context.expected_resolution_time}
- Priority: {context.priority.value}
- Last Updated: {datetime.now().isoformat()}"""

        timeline_entry = f"[{datetime.now().isoformat()}] RESOLUTION_STARTED - Active work initiated by {context.escalation_level.value}"

        suggested_action = "Monitor resolution progress. Prepare customer verification steps. Schedule post-resolution follow-up."

        return TicketMessage(
            customer_message=self._format_for_channel(customer_msg, context.channel),
            internal_note=internal_note,
            timeline_entry=timeline_entry,
            suggested_action=suggested_action
        )

    def _generate_waiting_customer(self, context: TicketContext) -> TicketMessage:
        """Awaiting customer information or action"""
        icon = self.STATUS_ICONS[TicketStatus.WAITING_CUSTOMER]
        
        required = "\n".join([f"• {detail}" for detail in context.required_details]) if context.required_details else "Additional information"
        
        customer_msg = f"""{icon} Action Required from Your End

Hi {context.user_name},

To proceed with resolving your request, we need a few more details from you.

Ticket ID: {context.ticket_id}
Status: Awaiting Your Response
Priority: {context.priority.value}

Please Provide:
{required}

How to Respond:
1. Reply to this message with the requested information
2. Or upload details via the support portal
3. Or send documents as attachments

Once we receive this information, we can continue immediately.

Thanks for your cooperation!"""

        internal_note = f"""[WAITING_CUSTOMER] Ticket {context.ticket_id} blocked - customer details required
- Required Details: {context.required_details}
- Request Sent: {datetime.now().isoformat()}
- Timeout for Response: 48 hours
- Auto-escalation if no response: After 48 hours
- Priority: {context.priority.value}"""

        timeline_entry = f"[{datetime.now().isoformat()}] AWAITING_CUSTOMER_INPUT - Additional information requested"

        suggested_action = "Set 48-hour timer for customer response. Create escalation alert if no response. Send reminder after 24 hours."

        return TicketMessage(
            customer_message=self._format_for_channel(customer_msg, context.channel),
            internal_note=internal_note,
            timeline_entry=timeline_entry,
            suggested_action=suggested_action
        )

    def _generate_escalated(self, context: TicketContext) -> TicketMessage:
        """Escalation to higher support tier"""
        icon = self.STATUS_ICONS[TicketStatus.ESCALATED]
        priority_icon = self.PRIORITY_INDICATORS[context.priority]
        
        customer_msg = f"""{icon} Ticket Escalated to Specialist Team

Hi {context.user_name},

Your issue requires additional expertise and has been escalated to our specialist team.

Ticket ID: {context.ticket_id}
Escalation Level: {context.escalation_level.value}
Priority: {priority_icon} {context.priority.value}

What This Means:
✓ Your case is now with our most experienced specialists
✓ You'll get a higher level of personalized attention
✓ Faster resolution timeline ({context.expected_resolution_time or '24-48 hours'})

Our Team is Reviewing:
• Your complete issue history
• All provided details and documentation
• Similar resolved cases

You'll hear from the specialist team shortly with updates.

Thank you for your trust in PARIVESH Support!"""

        internal_note = f"""[ESCALATED] Ticket {context.ticket_id} escalated to {context.escalation_level.value}
- Escalation Reason: {context.ticket_category} complexity/priority
- Original Assignment: L1 AI Agent
- New Assignment: {context.escalation_level.value}
- Escalation Time: {datetime.now().isoformat()}
- Priority: {context.priority.value}
- Expected SLA: {context.expected_resolution_time or '48 hours'}
- Follow-up Required: Yes"""

        timeline_entry = f"[{datetime.now().isoformat()}] ESCALATED - Case elevated to {context.escalation_level.value} due to complexity"

        suggested_action = "Assign to appropriate specialist. Brief specialist on case history. Set 2-hour first contact SLA. Monitor closely."

        return TicketMessage(
            customer_message=self._format_for_channel(customer_msg, context.channel),
            internal_note=internal_note,
            timeline_entry=timeline_entry,
            suggested_action=suggested_action
        )

    def _generate_resolved(self, context: TicketContext) -> TicketMessage:
        """Issue successfully resolved"""
        icon = self.STATUS_ICONS[TicketStatus.RESOLVED]
        
        customer_msg = f"""{icon} Issue Resolved Successfully

Hi {context.user_name},

Excellent news! Your issue has been successfully resolved.

Ticket ID: {context.ticket_id}
Status: Resolved
Resolution Confidence: {int(context.confidence_score * 100) if context.confidence_score else 'High'}%

What We Did:
{context.resolution_summary or 'Your issue has been addressed according to your requirements.'}

Next Steps:
1. Please verify the fix from your end
2. Test the functionality to ensure it works as expected
3. Let us know if the issue persists

If You Have Further Issues:
Feel free to reply to this message or create a new ticket. We're here to help!

Thank you for choosing PARIVESH Support. Your feedback helps us improve! 🙏"""

        internal_note = f"""[RESOLVED] Ticket {context.ticket_id} issue resolved
- Resolution Timestamp: {datetime.now().isoformat()}
- Resolution Method: {context.escalation_level.value}
- Confidence Score: {int(context.confidence_score * 100) if context.confidence_score else 'N/A'}%
- Resolution Summary: {context.resolution_summary}
- Customer Verification: PENDING
- Action: Request customer verification. Schedule follow-up if no response in 24 hours."""

        timeline_entry = f"[{datetime.now().isoformat()}] RESOLVED - Issue successfully addressed. Awaiting customer verification."

        suggested_action = "Send verification request. Set 24-hour follow-up timer. Prepare for closure if customer confirms. Collect feedback."

        return TicketMessage(
            customer_message=self._format_for_channel(customer_msg, context.channel),
            internal_note=internal_note,
            timeline_entry=timeline_entry,
            suggested_action=suggested_action
        )

    def _generate_closed(self, context: TicketContext) -> TicketMessage:
        """Ticket closed after resolution verified"""
        icon = self.STATUS_ICONS[TicketStatus.CLOSED]
        
        customer_msg = f"""{icon} Ticket Closed

Hi {context.user_name},

Your support ticket has been officially closed after successful verification.

Ticket ID: {context.ticket_id}
Status: Closed
Closure Date: {datetime.now().strftime('%B %d, %Y')}

Resolution Summary:
{context.resolution_summary or 'Your issue has been resolved to your satisfaction.'}

Need Help Again?
If you encounter any related issues in the future, feel free to reach out. We're always here to help!

Rate Your Experience:
Your feedback is valuable to us. Please take a moment to rate your support experience on our portal.

Thank you for being a valued PARIVESH customer! 🌟"""

        internal_note = f"""[CLOSED] Ticket {context.ticket_id} officially closed
- Closure Timestamp: {datetime.now().isoformat()}
- Final Status: RESOLVED and VERIFIED
- Resolution Method: {context.escalation_level.value}
- Customer Satisfaction: Presumed Positive (verified resolution)
- Ticket Closure: FINAL
- Archive Status: Ready for archival after 30 days"""

        timeline_entry = f"[{datetime.now().isoformat()}] CLOSED - Ticket closed after customer verification completed"

        suggested_action = "Archive ticket metadata. Schedule feedback survey. Add resolution pattern to knowledge base. Update metrics."

        return TicketMessage(
            customer_message=self._format_for_channel(customer_msg, context.channel),
            internal_note=internal_note,
            timeline_entry=timeline_entry,
            suggested_action=suggested_action
        )

    def _generate_reopened(self, context: TicketContext) -> TicketMessage:
        """Issue reopened after customer reports problem persists"""
        icon = self.STATUS_ICONS[TicketStatus.REOPENED]
        
        customer_msg = f"""{icon} Ticket Reopened

Hi {context.user_name},

Thank you for letting us know. Your ticket has been reopened for further investigation.

Ticket ID: {context.ticket_id}
Status: Reopened
Original Issue: {context.issue_summary}

What Happens Now:
✓ Our team will review what was previously done
✓ We'll investigate why the issue persists
✓ A specialist will be assigned for deeper analysis
✓ Higher priority given to resolution

You should expect an update within {context.expected_resolution_time or '2-4 hours'}.

We apologize for any inconvenience and appreciate your patience!"""

        internal_note = f"""[REOPENED] Ticket {context.ticket_id} reopened - customer reports issue persists
- Reopened Date: {datetime.now().isoformat()}
- Previous Resolution Status: FAILED
- Root Cause Analysis: REQUIRED
- New Assignment: {context.escalation_level.value}
- Priority: ESCALATED (was {context.priority.value})
- Action: Perform full root cause analysis. Don't apply same fix again."""

        timeline_entry = f"[{datetime.now().isoformat()}] REOPENED - Customer reported issue persists. RCA required."

        suggested_action = "Review original resolution. Perform root cause analysis. Escalate if same resolution attempted. Assign specialist immediately."

        return TicketMessage(
            customer_message=self._format_for_channel(customer_msg, context.channel),
            internal_note=internal_note,
            timeline_entry=timeline_entry,
            suggested_action=suggested_action
        )

    def _generate_generic(self, context: TicketContext) -> TicketMessage:
        """Fallback for unknown status"""
        customer_msg = f"""Ticket ID: {context.ticket_id}
Status: {context.ticket_status.value}
Priority: {context.priority.value}

Thank you for reaching out to PARIVESH Support. Your issue is being processed."""

        internal_note = f"[GENERIC] Ticket {context.ticket_id} - Status: {context.ticket_status.value}"
        timeline_entry = f"[{datetime.now().isoformat()}] STATUS_UPDATE - Status: {context.ticket_status.value}"
        suggested_action = "Clarify ticket status and assign appropriate team."

        return TicketMessage(
            customer_message=customer_msg,
            internal_note=internal_note,
            timeline_entry=timeline_entry,
            suggested_action=suggested_action
        )


# Example usage
if __name__ == "__main__":
    # Example 1: New ticket
    context1 = TicketContext(
        ticket_id="TKT-WHA-20260610-00025",
        ticket_status=TicketStatus.OPEN,
        ticket_category="Service Availability",
        priority=Priority.HIGH,
        escalation_level=EscalationLevel.L1_AI,
        issue_summary="Unable to upload ITR documents - file size error",
        user_name="Rajesh Kumar",
        channel=Channel.WHATSAPP,
        expected_resolution_time="Within 2 hours"
    )

    message1 = SupportCommunicator.generate(context1)
    print("=" * 80)
    print("TICKET OPENED - CUSTOMER MESSAGE:")
    print("=" * 80)
    print(message1.customer_message)
    print("\n" + "=" * 80)
    print("INTERNAL NOTE:")
    print("=" * 80)
    print(message1.internal_note)
    print("\n" + "=" * 80)
    print("TIMELINE ENTRY:")
    print("=" * 80)
    print(message1.timeline_entry)
    print("\n" + "=" * 80)
    print("SUGGESTED ACTION:")
    print("=" * 80)
    print(message1.suggested_action)

    # Example 2: Escalation
    context2 = TicketContext(
        ticket_id="TKT-WHA-20260610-00025",
        ticket_status=TicketStatus.ESCALATED,
        ticket_category="Service Availability",
        priority=Priority.HIGH,
        escalation_level=EscalationLevel.L2_SPECIALIST,
        issue_summary="Unable to upload ITR documents - file size error",
        user_name="Rajesh Kumar",
        channel=Channel.WHATSAPP,
        expected_resolution_time="Within 4 hours"
    )

    message2 = SupportCommunicator.generate(context2)
    print("\n\n" + "=" * 80)
    print("TICKET ESCALATED - CUSTOMER MESSAGE:")
    print("=" * 80)
    print(message2.customer_message)

    # Example 3: Resolution
    context3 = TicketContext(
        ticket_id="TKT-WHA-20260610-00025",
        ticket_status=TicketStatus.RESOLVED,
        ticket_category="Service Availability",
        priority=Priority.HIGH,
        escalation_level=EscalationLevel.L2_SPECIALIST,
        issue_summary="Unable to upload ITR documents - file size error",
        resolution_summary="Compressed PDF files to 2MB using recommended tool. Updated upload limit in system to 10MB. Customer successfully uploaded 8MB file.",
        user_name="Rajesh Kumar",
        channel=Channel.WHATSAPP,
        confidence_score=0.95
    )

    message3 = SupportCommunicator.generate(context3)
    print("\n\n" + "=" * 80)
    print("TICKET RESOLVED - CUSTOMER MESSAGE:")
    print("=" * 80)
    print(message3.customer_message)
