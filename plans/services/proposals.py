"""Proposal expiry rules, shared by Exercise and Recipe Alternatives."""

import datetime as dt

from django.utils import timezone

from accounts.models import User
from api import errors
from plans.models import Plan, Proposal

PROPOSAL_TTL = dt.timedelta(hours=24)


def _expiry_reason(
    proposal: Proposal | None,
    target_id: str,
    plan: Plan | None,
) -> str | None:
    if proposal is None:
        return 'The proposal does not exist'
    plan_id = (
        proposal.routine_id if proposal.kind == Proposal.EXERCISE else proposal.diet_id
    )
    checks = (
        (proposal.target_id != target_id, 'The proposal is for another item'),
        (proposal.accepted_at is not None, 'The proposal was already accepted'),
        (
            timezone.now() - proposal.created_at > PROPOSAL_TTL,
            'The proposal is older than 24 hours',
        ),
        (
            plan is None or plan_id != plan.pk,
            'The plan of the proposal is no longer active',
        ),
        (
            plan is not None and proposal.plan_version != plan.version,
            'The plan changed',
        ),
    )
    return next((message for failed, message in checks if failed), None)


def claim_proposal(
    *,
    user: User,
    proposal_id: str,
    kind: str,
    target_id: str,
    plan: Plan | None,
) -> Proposal:
    """Lock and mark a Proposal as accepted, or raise PROPOSAL_EXPIRED."""
    proposal = (
        Proposal.objects.select_for_update()
        .filter(public_id=proposal_id, user=user, kind=kind)
        .first()
    )
    reason = _expiry_reason(proposal, target_id, plan)
    if reason is not None:
        raise errors.proposal_expired(reason)
    proposal.accepted_at = timezone.now()
    proposal.save(update_fields=('accepted_at',))
    return proposal
