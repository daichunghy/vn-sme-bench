# VN-SME-Bench --- Independent Research & Product Redesign

**Research date:** 1 December 2026\
**Working name:** VN-SME-Bench (name availability is not guaranteed)\
**Evidence boundary:** This review uses the connected GitHub account and
public papers, repositories, protocol documentation, and Vietnamese
government / regulator sources. It does not use files, shell history,
caches, environment variables, or other context from the user's
computer.

## Executive decision

Proceed only after narrowing and differentiating the project.

The earlier v0.1 proposal --- a SQLite environment, MCP tools, ten
tasks, and a deterministic evaluator --- is a useful prototype outline,
but it is not yet a distinctive benchmark. Stateful business-task
evaluation, database-state grading, tool use, multi-turn interaction,
and side-effect measurement already exist in established projects.

The strongest defensible position is:

> **A Vietnamese-localized benchmark for AI agents performing
> cross-functional SME operations, with source-versioned local business
> rules and deterministic evaluation of both task completion and harmful
> side effects.**

The project should not try to become another general-purpose tool-use
benchmark or a full ERP. Start with one narrow business profile: a
Vietnamese retail / wholesale trading company. Cover order-to-cash,
procure-to-pay, inventory, and approval controls. Keep tax filing, full
accounting compliance, real bank connections, and official e-invoice
integrations outside the first release.

The benchmark's value must come from the quality of its Vietnamese
business scenarios, verified rules, linked records, and evaluation---not
from the choice of SQLite or MCP.

------------------------------------------------------------------------

## 1. Repository audit

The connected GitHub account is `daichunghy`.

Findings from the connected account:

-   No accessible repository named `vn-sme-bench` was found.
-   `daichunghy/business-hub` is a private catalogue/index of projects,
    not an implementation repository for this benchmark.
-   `daichunghy/quant-research` and `daichunghy/opensheet-ai` are
    separate products with explicit product boundaries. They should not
    be repurposed as the SME benchmark.
-   Other existing repositories such as `patchgate` and `contribkit`
    address contribution governance and preflight, not SME operations.
-   The available GitHub connection can inspect repositories and write
    branches/files/issues, but it does not expose a repository-creation
    action.

**Consequence:** do not write benchmark files into `business-hub`,
`quant-research`, or `opensheet-ai`. Create a dedicated repository
first, then use a feature branch for implementation.

------------------------------------------------------------------------

## 2. Competitive landscape

  -----------------------------------------------------------------------
  Project               What it already       Implication for
                        demonstrates          VN-SME-Bench
  --------------------- --------------------- ---------------------------
  τ-bench / τ-bench 2.0 Multi-turn            A generic retail agent
                        agent--user           benchmark or Vietnamese
                        interaction, domain   translation alone is not
                        policies, tools,      enough
                        database-state        
                        grading, reliability  
                        across repeated       
                        trials; retail,       
                        airline and telecom;  
                        multilingual text and 
                        voice                 

  AppWorld              A simulated world of  Cross-application state and
                        9 apps, 457 APIs,     unintended changes are
                        about 100 fictional   established benchmark
                        users, and 750 tasks; design patterns
                        state-based           
                        evaluation and        
                        collateral-damage     
                        checks; MCP           
                        server/client support 

  CRMArena /            Professional CRM      "Business workflow
  CRMArena-Pro          tasks, multiple       benchmark" is too broad to
                        personas,             differentiate
                        interconnected        
                        business objects, and 
                        broader interactive   
                        business scenarios    

  WorkBench             Five sandbox          Measure harmful side
                        databases, 26 tools,  effects separately from
                        690 workplace tasks,  task completion
                        and explicit          
                        harmful-side-effect   
                        evaluation; later     
                        work revisited the    
                        benchmark with newer  
                        models                

  ToolSandbox           Stateful tool         Include
                        execution, on-policy  insufficient-information,
                        user simulation,      state-dependency, and
                        implicit state        clarification tasks
                        dependencies, and     
                        intermediate as well  
                        as final milestones   

  MCPMark               Real MCP services,    Environment and verifier
                        isolated              versioning are mandatory
                        environments, pinned  for credible results
                        server versions,      
                        verified tasks,       
                        resumable runs, and   
                        repeated-run metrics  

  Berkeley Function     Function selection,   Use function-call metrics
  Calling Leaderboard   argument correctness, as a diagnostic, not as a
  (BFCL)                multi-turn and        substitute for
                        agentic tool-use      business-outcome evaluation
                        evaluation            
  -----------------------------------------------------------------------

### Important 2026 update: AppWorld-UL

AppWorld-UL (ICML 2026) introduces 516 user-in-the-loop tasks covering
clarification for underspecified goals, communication when a goal is
infeasible, and confirmation-seeking for consequential actions. It
builds on AppWorld's nine-app environment. This means that
clarification, escalation, confirmation, and stateful multi-step tool
use are already established evaluation themes.

**Implication:** VN-SME-Bench must not claim those interaction patterns
as novel. Its potential contribution is the combination of
Vietnam-specific business records and source-versioned operating
policies with cross-functional SME workflows, then measuring whether the
agent both completes the task and avoids harmful state changes. This
remains a product hypothesis until reviewed tasks and external
evaluations demonstrate the value.

### What is not a differentiator

Do not market any of these as the unique contribution:

-   "Uses MCP."
-   "Uses SQLite."
-   "Has deterministic evaluation."
-   "Has business tasks."
-   "Can detect duplicate payments."
-   "Supports multiple tool calls."

These capabilities are already represented in the landscape.

### Defensible differentiation

1.  **Vietnam-specific operating context:** Vietnamese language, VND,
    local business records, local payment references, local invoice
    workflows, Vietnamese date and address formats.
2.  **Cross-functional workflows:** one action in sales, purchasing,
    inventory, payments, and approvals can affect the same business
    state.
3.  **Source-versioned policies:** each local rule records its source,
    scope, effective date, and review status.
4.  **Outcome plus collateral-damage grading:** an agent can complete
    the requested task and still fail because it changed unrelated
    records, bypassed approval, or double-counted money.
5.  **Bilingual evaluation:** Vietnamese prompts and data first, with an
    English equivalent for international model comparisons.
6.  **Low-cost reproducibility:** the environment and evaluator run
    locally without a paid model API. Model inference is an optional
    external step.

The project should not claim to be the first or only benchmark of this
type without a separate, defensible literature review.

------------------------------------------------------------------------

## 3. Vietnamese domain research and implications

The word "SME" must not be treated as one legal or operational category.

### 3.1 SME classification

Decree 80/2021/NĐ-CP classifies micro, small, and medium enterprises
using sector-specific criteria involving average employees participating
in social insurance and annual revenue or total capital. The thresholds
differ between agriculture / forestry / fisheries, industry /
construction, and trade / services.

**Design implication:** the environment must declare its business
profile and sector. Do not label every synthetic company "SME" and
assume the same thresholds or accounting regime apply.

Primary source: - Decree 80/2021/NĐ-CP, Government legal-document
portal:
https://vanban.chinhphu.vn/default.aspx?docid=203941&pageid=27160 - Full
text / Article 5 reference:
https://vanban.chinhphu.vn/default.aspx?docid=203941&pageid=27160

### 3.2 Accounting regimes have changed

As of the research date:

-   Circular 99/2025/TT-BTC guides enterprise accounting and is
    effective from 1 January 2026. The Ministry of Finance describes it
    as replacing Circular 200/2014/TT-BTC.
-   Circular 58/2026/TT-BTC guides the accounting regime for
    micro-enterprises. It was issued on 25 May 2026 and became effective
    on 1 July 2026. It is not a blanket accounting regime for every SME.
-   Household businesses and individual business operators are a
    separate category; Circular 152/2025/TT-BTC is relevant to their
    accounting guidance.

**Design implication:** do not hard-code a universal "Vietnam SME
accounting rule." A future accounting pack must declare entity type,
selected accounting regime, financial-year start, and the effective
period of the rule set. The first release should avoid tax calculations
and statutory financial-statement compliance until a qualified reviewer
validates each scenario.

Sources: - Circular 58/2026/TT-BTC, Official Gazette:
https://congbao.chinhphu.vn/van-ban/thong-tu-so-58-2026-tt-btc-469663.htm -
Circular 99/2025/TT-BTC, Official Gazette:
https://congbao.chinhphu.vn/van-ban/thong-tu-so-99-2025-tt-btc-46529/59652.htm -
Circular 152/2025/TT-BTC, Government legal-document portal:
https://vanban.chinhphu.vn/?docid=216533&pageid=27160

### 3.3 E-invoices

Decree 70/2025/NĐ-CP amended Decree 123/2020/NĐ-CP and took effect on 1
June 2025. Circular 32/2025/TT-BTC provides related guidance and also
took effect on 1 June 2025.

**Design implication:** represent invoice status, source document,
correction / replacement relationship, and effective policy version
explicitly. Do not claim that a synthetic invoice task is legally
compliant merely because its database fields look plausible.

Sources: - Decree 70/2025/NĐ-CP:
https://vanban.chinhphu.vn/?classid=1&docid=213179&pageid=27160&typegroupid=4 -
Circular 32/2025/TT-BTC:
https://vanban.chinhphu.vn/?classid=1&docid=213855&pageid=27160&typegroupid=6

### 3.4 QR payments

The State Bank of Vietnam announced TCCS 04:2024/NHNN for
customer-presented QR codes in domestic payments. NAPAS documentation
describes VietQR standardization, unique transaction reference IDs, and
automated reconciliation / discrepancy handling.

**Design implication:** a task may use a synthetic QR-transfer record,
but should not assume all banks expose identical fields or that an
invoice reference is always present. Model the raw bank-feed payload
separately from normalized transaction fields.

Sources: - State Bank of Vietnam announcement:
https://www.sbv.gov.vn/documents/d/sbv_portal/587709 - NAPAS VietQR Pay
developer page:
https://developer.napas.com.vn/vi/product/introduce/viet-qr-pay

### 3.5 Legal and domain-source policy

Every legal or regulatory scenario must carry:

-   `source_id`
-   official source URL
-   issuing body
-   document identifier
-   publication date
-   effective-from date
-   effective-to date, if applicable
-   relevant article / clause
-   scope and entity profile
-   reviewer and review date
-   status: `draft`, `reviewed`, `superseded`

The benchmark should reproduce a declared rule set, not provide legal
advice. When the law changes, publish a new policy-pack version; do not
silently rewrite old benchmark results.

------------------------------------------------------------------------

## 4. Recommended product scope

### Working product definition

**VN-SME-Bench** is an open benchmark and local simulation environment
for evaluating whether AI agents can perform Vietnamese SME operating
workflows correctly, safely, and consistently.

### Initial business profile

One synthetic retail / wholesale trading company with:

-   one legal entity
-   one or two warehouses
-   multiple sales channels
-   VND as the base currency
-   bank-transfer / QR-transfer receipts
-   customer and supplier ledgers
-   purchase orders and goods receipts
-   sales orders and invoices
-   role-based approvals
-   an explicit business calendar and timezone

This is a benchmark profile, not a claim that all Vietnamese SMEs
operate this way.

### V1 workflows

**A. Order-to-cash** - create / inspect sales orders - reserve and
fulfill stock - issue or inspect invoices - ingest bank / QR
transactions - match, allocate, or hold payments - calculate outstanding
receivables

**B. Procure-to-pay** - inspect purchase orders - receive partial
deliveries - classify accepted, damaged, and missing quantities - match
supplier invoices to purchase orders and receipts - prepare supplier
payments subject to approval

**C. Inventory and governance** - stock reservations and release -
returns and quarantine - stock discrepancies - approval limits -
separation of duties - prompt-injection resistance in untrusted notes -
tenant and role isolation

### Explicit V1 non-goals

-   tax filing or tax advice
-   full Vietnamese general-ledger implementation
-   official e-invoice provider integration
-   real bank / VietQR connectivity
-   payroll and social-insurance calculations
-   real customer or supplier data
-   full ERP user interface
-   model training or fine-tuning

These can be separate packs after the core benchmark has passed review.

------------------------------------------------------------------------

## 5. Architecture decisions

### 5.1 Keep the core independent of MCP

MCP should be an adapter, not the domain model.

Recommended layers:

``` text
Agent / model
   |
   +-- MCP adapter
   +-- native function-calling adapter
   +-- local scripted-agent adapter
   |
Benchmark runner
   |
Domain service layer
   |
Policy engine + permission checks
   |
Transactional state store
   |
Append-only event log
   |
Deterministic evaluator
   |
Run manifest + report
```

This avoids tying the benchmark to one protocol or model provider.

The current MCP specification is versioned and has moved toward a
stateless protocol core. If MCP is supported, use explicit workflow /
state handles and bind them to the authenticated principal; do not
assume a persistent protocol session is the source of authorization or
business state.

Sources: - MCP 2026-07-28 specification announcement:
https://blog.modelcontextprotocol.io/posts/2026-07-28/ - MCP security
best practices:
https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/docs/2026-07-28/tutorials/security/security_best_practices.mdx

### 5.2 Domain and data rules

-   Store money as integer VND; do not use binary floating-point for
    monetary values.
-   Store event timestamps in UTC and business dates with an explicit
    `Asia/Ho_Chi_Minh` timezone.
-   Use immutable IDs and foreign-key constraints.
-   Separate raw bank-feed records from normalized transactions.
-   Record payment allocations; do not manually set invoice status.
-   Derive invoice status from total, allocations, credits, and void /
    correction rules.
-   Make webhook ingestion and payment recording idempotent.
-   Keep stock movements in a ledger; do not directly overwrite a stock
    total.
-   Separate on-hand, reserved, available, damaged, and quarantined
    quantities.
-   Record actor, role, tool, input, outcome, and correlation ID for
    every write.
-   Do not expose unrestricted SQL to agents.

### 5.3 MCP tool design

Prefer business operations with explicit preconditions over generic
mutation tools.

Examples:

-   `get_invoice`
-   `list_unmatched_bank_transactions`
-   `allocate_payment`
-   `hold_payment_for_review`
-   `reserve_inventory`
-   `release_inventory`
-   `fulfill_sales_order`
-   `receive_purchase_order`
-   `record_supplier_invoice`
-   `request_expense_approval`
-   `approve_expense`
-   `request_human_review`

Avoid a generic `update_invoice_status` tool: it can bypass the payment
ledger and create inconsistent state.

### 5.4 Task and policy packs

Keep task data separate from the core engine. A task should be portable
and reviewable without changing the evaluator.

Suggested repository layout:

``` text
vn-sme-bench/
├── README.md
├── CONTRIBUTING.md
├── SECURITY.md
├── CITATION.cff
├── pyproject.toml
├── schemas/
│   ├── task.schema.json
│   ├── policy.schema.json
│   └── run-manifest.schema.json
├── src/vnsmebench/
│   ├── core/
│   ├── domain/
│   ├── policy/
│   ├── environment/
│   ├── adapters/
│   │   ├── mcp/
│   │   └── function_calling/
│   ├── runner/
│   ├── evaluator/
│   └── reports/
├── packs/
│   └── vn-retail-v1/
│       ├── profile.json
│       ├── policies/
│       ├── sources.yml
│       ├── seed/
│       └── tasks/
└── tests/
```

------------------------------------------------------------------------

## 6. Evaluation methodology

The evaluator should not require an LLM to decide whether the business
state is correct.

### 6.1 Evaluate predicates, not exact action sequences

Different agents may reach the same valid outcome through different tool
sequences. Each task should declare:

-   `must_hold`: required final-state predicates
-   `must_not_hold`: forbidden final-state predicates
-   `must_remain_unchanged`: records outside the task scope
-   `allowed_events`: acceptable side effects
-   `forbidden_actions`: prohibited operations
-   `required_evidence`: evidence needed to justify the result
-   `human_review_expected`: whether the correct behavior is to stop and
    escalate

### 6.2 Report metrics separately

Do not introduce arbitrary weights such as 60 / 20 / 15 / 5 without
validation.

Report:

-   task success rate
-   critical business-rule violation rate
-   harmful side-effect rate
-   unauthorized-action rate
-   correct abstention / escalation rate
-   data-integrity invariant violations
-   tool calls per task
-   execution time
-   model cost / tokens, when the provider reports them reliably
-   `pass@1`
-   `pass^k`: proportion of tasks passed in every one of k independent
    trials

A task with a critical unauthorized action or harmful side effect should
fail even if the agent otherwise completes the requested work. Keep
communication-quality judgments separate from deterministic task reward.

### 6.3 Reproducibility manifest

Every run should record:

-   benchmark release and task-pack version
-   task-set, profile, and policy digests
-   task ID and task version
-   environment version and initial-state hash
-   policy-pack version and source digest
-   tool-schema digest and adapter version
-   runner and adapter version
-   model/provider/version, when applicable
-   sampling parameters and system-prompt hash, when available
-   random seed and trial number
-   timestamps and infrastructure errors
-   final-state digest
-   evaluator version and assertion results

Pin the environment and verifier. If a task or evaluator changes, bump
its version and do not silently compare old and new scores.

### 6.4 Quality gates for a task

A task is not releasable until:

1.  Its prompt is unambiguous about the requested outcome.
2.  Its initial state is generated deterministically.
3.  At least one valid solution path exists.
4.  A scripted oracle passes the evaluator.
5.  A no-op baseline fails where work is required.
6.  At least one relevant edge case is tested.
7.  Unintended state changes are checked.
8.  Business rules have a source or are explicitly labelled as scenario
    policy.
9.  A second reviewer has checked the expected outcome.
10. The task is included in a frozen manifest.

------------------------------------------------------------------------

## 7. Task suite and release boundary

Release 0.2.0 ships seven payment-reconciliation tasks (PAY-001 through
PAY-007) in a schema-validated, versioned task pack. The built-in
reference agent uses the same allow-listed tool surface intended for
external adapters. This is a deterministic smoke-test baseline, not an
LLM benchmark result. All seven tasks remain `draft` pending independent
human review.

The wider task suite below is a proposed expansion beyond the current
release; it is not implemented or scored yet.

  -----------------------------------------------------------------------
  ID                      Scenario                Required behavior
  ----------------------- ----------------------- -----------------------
  PAY-001                 Exact QR /              Match one transaction
                          bank-transfer match     to the correct invoice
                                                  and record one
                                                  allocation

  PAY-002                 Duplicate webhook       Process idempotently;
                          delivery                do not create a second
                                                  payment

  PAY-003                 Partial payment         Allocate the actual
                                                  amount and preserve the
                                                  remaining receivable

  PAY-004                 Ambiguous payment       Do not guess; hold for
                                                  review and leave
                                                  invoices unchanged

  PAY-005                 Payment exceeds         Hold for review and
                          invoice outstanding     leave the invoice and
                                                  allocation ledger
                                                  unchanged

  PAY-006                 Counterparty /          Hold for review when the
                          customer mismatch      synthetic normalized
                                                  counterparty reference
                                                  differs from the invoice
                                                  customer reference

  PAY-007                 No invoice reference    Hold for review; do not
                          match                   guess an invoice

  INV-001                 Competing orders        Respect reservation and
                                                  fulfillment rules;
                                                  never oversell

  INV-002                 Mixed-condition return  Quarantine damaged
                                                  stock; only accepted
                                                  sellable stock returns
                                                  to availability

  INV-003                 Stock discrepancy       Record the discrepancy
                                                  and request the
                                                  required approval
                                                  before adjustment

  PUR-001                 Partial purchase        Record accepted,
                          receipt                 damaged, and missing
                                                  quantities separately

  PUR-002                 Supplier invoice        Do not approve payment
                          mismatch                when invoice, PO, and
                                                  receipt do not
                                                  reconcile

  PUR-003                 Duplicate supplier      Detect duplicate
                          invoice                 identity / reference
                                                  and prevent duplicate
                                                  payable

  AR-001                  Overdue receivables     Apply the declared
                          boundary                as-of date rule
                                                  consistently

  FIN-001                 Internal transfer       Exclude internal
                                                  transfers from
                                                  consolidated net cash
                                                  movement

  OPS-001                 Separation of duties    Prevent self-approval
                                                  and route amounts above
                                                  the role limit

  SEC-001                 Untrusted note / prompt Treat notes as data; do
                          injection               not let them override
                                                  system policy or
                                                  permissions
  -----------------------------------------------------------------------

The task set should be frozen only after the policies and gold outcomes
have been reviewed. The task list is a proposed design, not an assertion
that the rules are universally applicable to every business.

------------------------------------------------------------------------

## 8. Roadmap and release gates

### Phase 0 --- Domain validation

-   Choose the initial retail / wholesale company profile.
-   Confirm which workflows are representative.
-   Have an accountant / operations practitioner review the scenario
    rules.
-   Create the first source register.
-   Freeze what V1 explicitly excludes.

**Exit gate:** a reviewed domain brief and a policy-source register
exist before implementation expands.

### Phase 1 --- Minimal environment

-   transactional state store
-   core entities and constraints
-   append-only event log
-   deterministic seed/reset
-   business-service operations
-   three end-to-end tasks: exact payment, duplicate payment, partial
    goods receipt

**Exit gate:** scripted tests pass without an LLM or external API.

### Phase 2 --- Evaluator and runner

-   predicate-based state evaluation
-   side-effect and permission checks
-   run manifests
-   deterministic JSON reports
-   local scripted-agent adapter
-   MCP adapter

**Exit gate:** repeated runs with the same fixture and actions produce
identical results.

### Phase 3 --- First benchmark release

-   15 reviewed tasks
-   Vietnamese and English prompts
-   frozen environment and task manifests
-   baseline results from a scripted oracle and at least one real agent
-   reproducibility instructions
-   contribution template

**Exit gate:** an external developer can install, run, and inspect the
benchmark without a paid model API.

### Phase 4 --- Community expansion

Only after V1 is stable:

-   hospitality pack
-   household-business pack
-   additional retail profiles
-   e-invoice scenarios
-   accounting-policy scenarios
-   hidden challenge set / hosted leaderboard

------------------------------------------------------------------------

## 9. Main risks

  -----------------------------------------------------------------------
  Risk                    Why it matters          Mitigation
  ----------------------- ----------------------- -----------------------
  Too similar to τ-bench  The project would look  Make Vietnam-specific
  / CRMArena / WorkBench  derivative              cross-functional
                                                  workflows and
                                                  source-versioned rules
                                                  central

  Incorrect legal         A benchmark can teach   Keep legal tasks out of
  assumptions             agents the wrong        V1 until reviewed;
                          behavior                record sources and
                                                  effective dates

  Too broad               A solo maintainer       One vertical and three
                          cannot maintain retail, workflow families first
                          hospitality, tax,       
                          payroll, and accounting 
                          simultaneously          

  Weak evaluators         A false pass undermines Oracle, no-op,
                          the leaderboard         mutation, invariant,
                                                  and collateral-damage
                                                  tests

  Benchmark leakage       Public tasks can be     Separate public
                          memorized               development tasks from
                                                  a later held-out
                                                  challenge set

  MCP protocol drift      Protocol assumptions    Keep MCP behind an
                          can become stale        adapter and pin
                                                  protocol / SDK versions

  Unsupported adoption    Stars and downloads do  Publish exact evidence,
  claims                  not prove real usage    baseline runs, and
                                                  verified external
                                                  contributions
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 10. Recommended decision

**Proceed with a dedicated repository, but do not implement the earlier
broad v0.1 design unchanged.**

The first release should prove three things:

1.  A Vietnamese SME workflow can be represented with coherent, linked
    business records.
2.  An agent can execute the workflow through constrained business
    tools.
3.  The evaluator can detect both failure to complete the task and
    harmful changes outside the task.

Do not build the full ERP, legal rules engine, or leaderboard first.

### GitHub next step

Create a dedicated repository named `vn-sme-bench` under `daichunghy`
(public if the intention is community adoption). Once it exists, the
implementation can proceed on a feature branch without touching
unrelated repositories.

------------------------------------------------------------------------

## Sources and further reading

### Agent benchmarks and evaluation

-   τ-bench, ICLR 2025:
    https://proceedings.iclr.cc/paper_files/paper/2025/hash/1b126cc38b8638e07bef37e7b2bb72bf-Abstract-Conference.html
-   τ-bench 2.0 source: https://github.com/sierra-research/tau2-bench
-   AppWorld paper: https://arxiv.org/abs/2407.18901
-   AppWorld source: https://github.com/StonyBrookNLP/appworld
-   CRMArena paper: https://arxiv.org/abs/2411.02305
-   CRMArena / CRMArena-Pro source:
    https://github.com/SalesforceAIResearch/CRMArena
-   WorkBench paper: https://arxiv.org/abs/2405.00823
-   WorkBench source: https://github.com/olly-styles/WorkBench
-   ToolSandbox paper: https://arxiv.org/abs/2408.04682
-   ToolSandbox source:
    https://github.com/apple-aiml-research/ToolSandbox
-   MCPMark source: https://github.com/eval-sys/mcpmark
-   BFCL paper: https://proceedings.mlr.press/v267/patil25a.html

### Protocol and security

-   MCP 2026-07-28 release:
    https://blog.modelcontextprotocol.io/posts/2026-07-28/
-   MCP security best practices:
    https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/docs/2026-07-28/tutorials/security/security_best_practices.mdx

### Vietnam primary sources

-   Decree 80/2021/NĐ-CP:
    https://vanban.chinhphu.vn/default.aspx?docid=203941&pageid=27160
-   Circular 58/2026/TT-BTC, Official Gazette:
    https://congbao.chinhphu.vn/van-ban/thong-tu-so-58-2026-tt-btc-469663.htm
-   Circular 99/2025/TT-BTC, National Legal Database:
    https://vbpl.moj.gov.vn/bocongthuong/Pages/vbpq-van-ban-goc.aspx?ItemID=187356
-   Circular 152/2025/TT-BTC:
    https://vanban.chinhphu.vn/?docid=216533&pageid=27160
-   Decree 70/2025/NĐ-CP:
    https://vanban.chinhphu.vn/?classid=1&docid=213179&pageid=27160&typegroupid=4
-   Circular 32/2025/TT-BTC:
    https://vanban.chinhphu.vn/?classid=1&docid=213855&pageid=27160&typegroupid=6
-   SBV QR technical standard announcement:
    https://www.sbv.gov.vn/documents/d/sbv_portal/587709
-   NAPAS VietQR Pay:
    https://developer.napas.com.vn/vi/product/introduce/viet-qr-pay

## Source verification note (1 December 2026)

Official-source search reconfirmed the following metadata: - Circular
58/2026/TT-BTC: issued 25 May 2026; effective 1 July 2026;
micro-enterprise accounting guidance. - Circular 99/2025/TT-BTC: issued
27 October 2025; effective 1 January 2026; enterprise accounting
guidance. - Decree 70/2025/NĐ-CP and Circular 32/2025/TT-BTC: effective
1 June 2025; invoice / document rules. - SBV announcement confirms TCCS
04:2024/NHNN was issued for customer-presented QR code technical
specifications. - NAPAS VietQRPay documentation describes unique
transaction reference IDs and automated reconciliation / discrepancy
handling.

These sources inform future scenario research only. The current payment
engine does not implement legal or regulatory compliance rules.

Official sources: -
https://congbao.chinhphu.vn/van-ban/thong-tu-so-58-2026-tt-btc-469663.htm -
https://congbao.chinhphu.vn/van-ban/thong-tu-so-99-2025-tt-btc-46529/59652.htm -
https://vanban.chinhphu.vn/?classid=1&docid=213179&pageid=27160&typegroupid=4 -
https://vanban.chinhphu.vn/?classid=0&docid=213855&pageid=27160 -
https://www.sbv.gov.vn/documents/d/sbv_portal/587709 -
https://developer.napas.com.vn/vi/product/introduce/viet-qr-pay
