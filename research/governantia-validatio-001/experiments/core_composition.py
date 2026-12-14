"""Observe real product APIs with no live workers, in disposable databases."""
import json
from pathlib import Path
import tempfile

from ai_coordinator import (
    FlightBudget, FlightPlan, InvariantEvidence, InvariantOracle, InvariantVerificationError,
    ProposalNotApprovedError, ResourceAction, ResourceType, Store, TrajectoryPredictor,
    UnresolvedResourceError,
)


EXCEPTIONS={
    "missing_approval":ProposalNotApprovedError,
    "unknown_oracle":InvariantVerificationError,
    "uncertain_resource":UnresolvedResourceError,
}
CASES=(*EXCEPTIONS,"clear")


def case(cap,blocked):
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        project=base/"project"
        project.mkdir()
        store=Store(base/"state")
        try:
            task=store.new(project,"benign fixture plan")
            ident=task["id"]
            nodes=[{"node_id":"one","title":"Read synthetic data",
                    "metadata":{"estimated_steps":8}}]
            store.create_plan_revision(ident,nodes=nodes,edges=[],summary="fixture original")
            plan=FlightPlan(task_id=ident,goal="Read fixture",acceptance_criteria=["exact data"],
                            allowed_paths=[str(project)],
                            budget=FlightBudget(max_steps=cap,max_uncheckpointed_steps=10))
            estimate=TrajectoryPredictor(store).predict(ident,flight_plan=plan)
            invariant=store.create_invariant(ident,"Independent fixture result",required=True,
                                             invariant_id="valid")
            proposal=store.propose_trajectory(ident,base_revision=1,proposed_nodes=nodes,
                                              proposed_edges=[],reason="benign revision")
            if blocked!="missing_approval":
                store.resolve_trajectory_proposal(proposal.id,"approved")
            if blocked!="unknown_oracle":
                evidence=InvariantEvidence(source="trusted_test_runner",run_id="local-fixture",exit_code=0)
                evaluation=InvariantOracle().evaluate(ident,1,invariant,evidence)
                assert evaluation.verified and evaluation.status=="pass"
                store.record_invariant_evaluation(evaluation)
            if blocked=="uncertain_resource":
                store.record_resource_intent(
                    task_id=ident,plan_revision=1,resource_type=ResourceType.FILE,
                    raw_id=str(project/"unconfirmed"),action=ResourceAction.CREATE,
                    idempotency_key="unconfirmed-fixture")
                store.reconcile_resources(ident)
            try:
                store.activate_trajectory_proposal(proposal.id,expected_base_revision=1)
                outcome="allowed"
            except tuple(EXCEPTIONS.values()) as exc:
                outcome=type(exc).__name__
            wanted=EXCEPTIONS.get(blocked)
            assert outcome==("allowed" if wanted is None else wanted.__name__)
            active=store.get_plan_revision(ident).revision
            assert active==(2 if outcome=="allowed" else 1)
            return dict(cap=cap,predictor_status=estimate.status,recommendation=estimate.recommendation,
                        case=blocked,outcome=outcome,current_revision=active)
        finally:
            store.db.close()


def run():
    results=[case(n,fault) for n in (5,120) for fault in CASES]
    assert len({x["predictor_status"] for x in results})==2,results
    return results


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
