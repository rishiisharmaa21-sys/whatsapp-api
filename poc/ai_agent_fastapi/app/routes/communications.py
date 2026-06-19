"""
API endpoints for Support Communication Agent
Generates professional ticket update messages
"""

from fastapi import APIRouter, HTTPException, Body
from pydantic import BaseModel, Field
from typing import Optional, List
from enum import Enum
from app.support_communicator import (
    SupportCommunicator,
    TicketContext,
    TicketStatus,
    Priority,
    EscalationLevel,
    Channel,
    TicketMessage,
)

router = APIRouter(prefix="/api/communications", tags=["communications"])


# ============================================================================
# Request/Response Models
# ============================================================================

class GenerateMessageRequest(BaseModel):
    """Request to generate ticket update messages"""
    ticket_id: str = Field(..., description="Unique ticket identifier")
    ticket_status: str = Field(
        ...,
        description="Current ticket status (Open, Under Review, In Progress, etc.)"
    )
    ticket_category: str = Field(
        ...,
        description="Issue category (e.g., Technical Support, Documentation, etc.)"
    )
    priority: str = Field(
        ...,
        description="Priority level (Critical, High, Medium, Low)"
    )
    escalation_level: str = Field(
        default="L1 - AI Agent",
        description="Support team level handling the ticket"
    )
    issue_summary: str = Field(
        ...,
        description="Brief summary of the issue"
    )
    resolution_summary: Optional[str] = Field(
        default=None,
        description="Resolution details (if resolved)"
    )
    expected_resolution_time: Optional[str] = Field(
        default="Within 24 hours",
        description="Expected timeline for resolution"
    )
    confidence_score: Optional[float] = Field(
        default=None,
        ge=0,
        le=1,
        description="AI confidence score (0-1)"
    )
    user_name: str = Field(
        default="Valued Customer",
        description="Customer name"
    )
    channel: str = Field(
        default="WhatsApp",
        description="Communication channel (WhatsApp, Email, Support Portal)"
    )
    required_details: Optional[List[str]] = Field(
        default=None,
        description="List of details required from customer"
    )


class TicketMessageResponse(BaseModel):
    """Generated ticket message response"""
    ticket_id: str
    customer_message: str = Field(
        ...,
        description="Customer-facing message (optimized for channel)"
    )
    internal_note: str = Field(
        ...,
        description="Internal agent note for team coordination"
    )
    timeline_entry: str = Field(
        ...,
        description="Ticket timeline entry (audit trail)"
    )
    suggested_action: str = Field(
        ...,
        description="Recommended next action for support team"
    )
    message_timestamp: str = Field(
        ...,
        description="ISO timestamp when message was generated"
    )
    channel: str = Field(
        ...,
        description="Communication channel used"
    )


class TemplatePreviewResponse(BaseModel):
    """Preview of message templates for all statuses"""
    status: str
    icon: str
    customer_preview: str
    use_case: str


# ============================================================================
# Endpoints
# ============================================================================

@router.post(
    "/generate",
    response_model=TicketMessageResponse,
    summary="Generate professional ticket update messages",
    description="Generates customer-facing, internal, and timeline messages for a ticket based on its current status and context."
)
async def generate_message(request: GenerateMessageRequest) -> TicketMessageResponse:
    """
    Generate professional support messages for a ticket.
    
    Validates input, creates ticket context, generates appropriate messages
    based on ticket status, and returns formatted output.
    
    Args:
        request: Ticket context and status information
        
    Returns:
        TicketMessageResponse with customer message, internal note, timeline entry, and suggested action
        
    Raises:
        HTTPException: If status or priority enums are invalid
    """
    try:
        # Validate and map string inputs to enums
        try:
            status = TicketStatus(request.ticket_status)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid ticket_status. Valid values: {[s.value for s in TicketStatus]}"
            )

        try:
            priority = Priority(request.priority)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid priority. Valid values: {[p.value for p in Priority]}"
            )

        try:
            escalation = EscalationLevel(request.escalation_level)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid escalation_level. Valid values: {[e.value for e in EscalationLevel]}"
            )

        try:
            channel = Channel(request.channel)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid channel. Valid values: {[c.value for c in Channel]}"
            )

        # Create ticket context
        context = TicketContext(
            ticket_id=request.ticket_id,
            ticket_status=status,
            ticket_category=request.ticket_category,
            priority=priority,
            escalation_level=escalation,
            issue_summary=request.issue_summary,
            resolution_summary=request.resolution_summary,
            expected_resolution_time=request.expected_resolution_time,
            confidence_score=request.confidence_score,
            user_name=request.user_name,
            channel=channel,
            required_details=request.required_details,
        )

        # Generate messages
        ticket_message: TicketMessage = SupportCommunicator.generate(context)

        # Return formatted response
        return TicketMessageResponse(
            ticket_id=request.ticket_id,
            customer_message=ticket_message.customer_message,
            internal_note=ticket_message.internal_note,
            timeline_entry=ticket_message.timeline_entry,
            suggested_action=ticket_message.suggested_action,
            message_timestamp=ticket_message.message_timestamp,
            channel=request.channel,
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error generating message: {str(e)}"
        )


@router.get(
    "/templates",
    response_model=list,
    summary="Get all message templates preview",
    description="Returns preview of message templates for each ticket status."
)
async def get_templates():
    """
    Get preview of all message templates for different ticket statuses.
    
    Returns:
        List of template previews showing customer message for each status
    """
    templates = []
    
    for status in TicketStatus:
        # Create sample context for this status
        context = TicketContext(
            ticket_id="TKT-EXAMPLE-00000",
            ticket_status=status,
            ticket_category="Example Category",
            priority=Priority.MEDIUM,
            escalation_level=EscalationLevel.L1_AI,
            issue_summary="Sample issue for template preview",
            user_name="Sample Customer",
            channel=Channel.WHATSAPP,
            expected_resolution_time="Within 24 hours"
        )
        
        if status == TicketStatus.RESOLVED:
            context.resolution_summary = "Issue has been successfully resolved."
            context.confidence_score = 0.95
        elif status == TicketStatus.WAITING_CUSTOMER:
            context.required_details = ["Order number", "Receipt", "Photo of issue"]
        
        message = SupportCommunicator.generate(context)
        
        templates.append({
            "status": status.value,
            "customer_message_preview": message.customer_message[:200] + "...",
            "channel_optimized": True,
        })
    
    return templates


@router.post(
    "/validate",
    summary="Validate ticket context for message generation",
    description="Validates that all required fields are present and valid before message generation."
)
async def validate_context(request: GenerateMessageRequest):
    """
    Validate ticket context fields before message generation.
    
    Useful for API clients to pre-validate their requests.
    """
    errors = []
    
    # Validate required fields
    if not request.ticket_id:
        errors.append("ticket_id is required")
    if not request.ticket_status:
        errors.append("ticket_status is required")
    if not request.ticket_category:
        errors.append("ticket_category is required")
    if not request.priority:
        errors.append("priority is required")
    if not request.issue_summary:
        errors.append("issue_summary is required")
    
    # Validate enums
    valid_statuses = [s.value for s in TicketStatus]
    if request.ticket_status and request.ticket_status not in valid_statuses:
        errors.append(f"ticket_status must be one of: {valid_statuses}")
    
    valid_priorities = [p.value for p in Priority]
    if request.priority and request.priority not in valid_priorities:
        errors.append(f"priority must be one of: {valid_priorities}")
    
    valid_escalations = [e.value for e in EscalationLevel]
    if request.escalation_level not in valid_escalations:
        errors.append(f"escalation_level must be one of: {valid_escalations}")
    
    valid_channels = [c.value for c in Channel]
    if request.channel not in valid_channels:
        errors.append(f"channel must be one of: {valid_channels}")
    
    # Validate confidence score
    if request.confidence_score is not None:
        if not (0 <= request.confidence_score <= 1):
            errors.append("confidence_score must be between 0 and 1")
    
    if errors:
        raise HTTPException(
            status_code=400,
            detail={"validation_errors": errors}
        )
    
    return {
        "valid": True,
        "message": "All fields are valid and ready for message generation"
    }


@router.get(
    "/enums/statuses",
    summary="Get valid ticket statuses"
)
async def get_statuses():
    """Get all valid ticket statuses"""
    return {
        "statuses": [{"value": s.value, "name": s.name} for s in TicketStatus]
    }


@router.get(
    "/enums/priorities",
    summary="Get valid priority levels"
)
async def get_priorities():
    """Get all valid priority levels"""
    return {
        "priorities": [{"value": p.value, "name": p.name} for p in Priority]
    }


@router.get(
    "/enums/escalations",
    summary="Get valid escalation levels"
)
async def get_escalations():
    """Get all valid escalation levels"""
    return {
        "escalations": [{"value": e.value, "name": e.name} for e in EscalationLevel]
    }


@router.get(
    "/enums/channels",
    summary="Get valid communication channels"
)
async def get_channels():
    """Get all valid communication channels"""
    return {
        "channels": [{"value": c.value, "name": c.name} for c in Channel]
    }


@router.get(
    "/health",
    summary="Health check for communication service"
)
async def health_check():
    """Service health check endpoint"""
    return {
        "status": "healthy",
        "service": "Support Communication Agent",
        "version": "1.0.0"
    }
