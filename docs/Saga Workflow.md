# Premium purchase workflow

The scenario is a premium subscription whose payment provider reports a reversal after the purchase appears complete. Payment, subscription and notification run as separate simulated participants; User Profile is the existing microservice. Each message carries the same SagaId and UserId. The coordinator saves the current phase before publishing the next command.

## Successful purchase

```mermaid
sequenceDiagram
    participant C as Coordinator
    participant P as Payment
    participant S as Subscription
    participant U as User Profile
    participant N as Notification
    C->>P: ChargePremium
    P-->>C: PremiumCharged
    C->>S: ActivatePremium
    S-->>C: PremiumActivated
    C->>U: ApplyPremiumBadge
    U-->>C: PremiumBadgeApplied
    C->>N: SendPremiumWelcome
    N-->>C: PremiumWelcomeSent
    Note over C: Completed
```

## Failure paths

```mermaid
flowchart TD
    A[StartPremiumPurchase] --> B[ChargePremium]
    B -->|PremiumChargeFailed| F[Failed: nothing to refund]
    B -->|PremiumCharged| C[ActivatePremium]
    C -->|PremiumActivationFailed| R[RefundPremium]
    C -->|PremiumActivated| D[ApplyPremiumBadge]
    D -->|PremiumBadgeFailed| X[DeactivatePremium]
    D -->|PremiumBadgeApplied| E[SendPremiumWelcome]
    E -->|PremiumWelcomeFailed| Y[RemovePremiumBadge]
    E -->|PremiumWelcomeSent| H[Completed]
    Y -->|PremiumBadgeRemoved| X
    X -->|PremiumDeactivated| R
    R -->|PremiumRefunded| Z[Compensated]
    Y -->|PremiumBadgeRemovalFailed| M[AttentionRequired]
    X -->|PremiumDeactivationFailed| M
    R -->|PremiumRefundFailed| M
```

## Late payment reversal

```mermaid
sequenceDiagram
    participant P as Payment
    participant C as Coordinator
    participant U as User Profile
    participant S as Subscription
    participant N as Notification
    P-->>C: PremiumChargeReversed
    Note over C: Already completed; provider reversed charge
    C->>U: RemovePremiumBadge
    U-->>C: PremiumBadgeRemoved
    C->>S: DeactivatePremium
    S-->>C: PremiumDeactivated
    C->>N: SendPremiumCorrection
    N-->>C: PremiumCorrectionSent
    Note over C: Compensated; no second refund
```

| Step | Starts with | Success | Failure | Compensation if a later step fails |
| --- | --- | --- | --- | --- |
| Purchase | StartPremiumPurchase | ChargePremium dispatched | Invalid input rejected before starting | None |
| Payment | ChargePremium | PremiumCharged | PremiumChargeFailed | RefundPremium, unless already reversed |
| Subscription | ActivatePremium | PremiumActivated | PremiumActivationFailed | DeactivatePremium |
| Profile | ApplyPremiumBadge | PremiumBadgeApplied | PremiumBadgeFailed | RemovePremiumBadge |
| Notification | SendPremiumWelcome | PremiumWelcomeSent | PremiumWelcomeFailed | SendPremiumCorrection if already delivered |

Each compensating command returns a success or failure event: PremiumRefunded/PremiumRefundFailed, PremiumDeactivated/PremiumDeactivationFailed, PremiumBadgeRemoved/PremiumBadgeRemovalFailed and PremiumCorrectionSent/PremiumCorrectionFailed. A failed compensation changes the saved phase to AttentionRequired. A reversal arriving while another action is still in flight also needs reconciliation; the coordinator cannot know whether that action succeeded.

The late reversal removes access and the badge, but it cannot undo premium features already used or the welcome notice already seen. The correction explains the change. In the simulation the original notice and correction are recorded separately. The coordinator retains completed saga state so a delayed event still has something to correlate with. The broker test verifies the completed and compensated states and confirms no second refund.
