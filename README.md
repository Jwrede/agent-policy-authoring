# agent-policy-authoring

An LLM writes the authorization policy for an ERP agent's tool calls from rules in natural
language, in Cedar, the way Amazon Bedrock AgentCore Policy offers it. Before such a policy goes
live it has to pass a deployment gate. This repository measures how often LLM-written policies
are wrong and which checks catch the errors:

- Cedar's schema validation (the check AgentCore runs on each generated policy),
- a boundary test suite of 43 requests written from the rules before any policy was generated,
- a traffic check: every Cedar request derived from 432 recorded runs of a service desk agent
  against an SAP CAP service (OData V4), decided by the candidate and by a hand-written reference
  policy.

Haiku 5.5 and Sonnet 5.6 each wrote 30 policies, once in one shot and twice with a repair loop
(validator errors only, or validator errors plus failing suite cases).

This is a work sample and a measurement on synthetic data, not a customer project.

## Why

Agents that write to business systems need authorization outside the model, and the platforms now
let teams write that authorization in natural language:

- AWS, [Policy in Amazon Bedrock AgentCore is now generally available](https://aws.amazon.com/about-aws/whats-new/2026/03/policy-amazon-bedrock-agentcore-generally-available)
  (03.03.2026): "Teams can author policies using natural language that automatically converts to
  Cedar, the AWS open-source policy language."
- AgentCore documentation, [Writing policies in natural language](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy-natural-language.html):
  step 3 of the workflow is "Verify generated policies match your requirements"; "Natural language
  is flexible, but precision is essential for security."
- AgentCore documentation, [per-policy validation](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy-generation-validation.html):
  "Each generated policy is validated against the gateway schema"; the findings are VALID,
  INVALID, NOT_TRANSLATABLE, ALLOW_ALL, ALLOW_NONE, DENY_ALL and DENY_NONE, and for VALID the
  recommended action is "No action required. The policy is ready to use." How to verify that a
  valid policy matches the requirements is left to the team.
- Projects on freelancermap ask for agents on AWS Bedrock and for authorization concepts for AI
  access (read 22.12. and 24.12.2026): Sapres Technologies, "AI Agent Developer (m/w/d) - LangChain /
  Bedrock Agents" (21.10.2026); One Day Ahead, "Agentic AI Engineer mit LLM/Multi-Agent-Erfahrung"
  (28.09.2026); Dietrich Spohr Personalagentur, "KI-Experte im SAP-Umfeld" (15.10.2026): "Anbindung
  der KI-Plattform an SAP, inklusive Berechtigungskonzept für KI-Zugriffe"; Randstad Professional,
  "AI Platform Engineer - Agentic Systems & Cloud (m/w/d)" (28.10.2026): "Sicherheits-Guardrails
  sowie Human-in-the-Loop-Prüfpunkte". No ad found names Cedar or AgentCore Policy.
- [OWASP Top 10 for Agentic Applications 2026, ASI02](https://genai.owasp.org/agentic-applications-2026/asi02-tool-misuse-and-exploitation/):
  "A pre-execution Policy Enforcement Point (PEP/PDP) validates intent and arguments".
  Microsoft Developer Blog, [Securing MCP](https://developer.microsoft.com/blog/securing-mcp-a-control-plane-for-agent-tool-execution/)
  (22.04.2026): "Declarative rules (YAML, OPA/Rego, or Cedar) are evaluated deterministically before
  every tool invocation". In [awslabs/open-agentic-platform #152](https://github.com/awslabs/open-agentic-platform/issues/152)
  (11/2026) a customer asks "can we use something like OPA?" for agent tool calls.

The sources say the generated policy should be checked. None of them says how often a generated
policy is wrong in a way the schema check does not see, or what a test suite adds.

## How it works

```
 policy/rules.md (6 desk rules in natural language) + policy/desk.cedarschema
        |
        v
 claude -p (Haiku 5.5 or Sonnet 5.6, no tools, structured output)  ->  Cedar policy set
        |                     ^
        |   repair variants:  | validator errors (and failing suite cases), at most 2 rounds
        v                     |
 deployment gate: parses -> Cedar validator against the schema -> 43 suite cases (policy/suite.yaml)
        |
        v
 traffic check: 1,278 Cedar requests from 432 recorded agent runs, candidate vs. reference policy
        ^
        | traffic/requests.jsonl
 traffic builder: recorded tool calls -> fresh SAP CAP service (OData V4) -> enforcement point
 reads the facts from the ERP (order owner and status, item, stock, deliveries, earlier returns)
 -> Cedar requests; reference decision compared with the recorded OPA decision
```

- **ERP and agent traffic**: the CAP service and the 432 recorded runs of the guarded setups of
  [agent-guardrails-opa](https://github.com/Jwrede/agent-guardrails-opa) (36 customer mails, Haiku
  and Sonnet, 3 runs each, rules enforced by an OPA policy in the MCP server). The runs are in
  `traffic/agent-runs.jsonl`: each tool call as the model wrote it, the result it got and OPA's
  decision. The service is the order-to-cash slice of a fictitious wholesaler, all data synthetic.
- **Enforcement point** (`src/apa/pep.py`): reads the facts for a call from the ERP as the OPA
  enforcement point did, and builds the Cedar request. A write is one request (actions
  `UpdateOrder`, `UpdateItem`, `CreateReturn`, `CreateTicket`); a read is one `Read` request per
  returned row, and denied rows are withheld. The principal is the signed-in customer, set by the
  operator. Calls on an order or item that does not exist are refused before the policy.
- **Traffic builder** (`apa traffic`): replays every recorded run against a fresh CAP service,
  executes a write only if OPA allowed it, checks every result against the recording and stores
  the Cedar requests with their entities in `traffic/requests.jsonl`. The reference Cedar policy
  (`policy/reference-v1.cedar`, `-v2` for the four mails with a 14-day return window) decides all
  1,150 policy-checked calls as OPA did (127 denied writes, 45 withheld rows).
- **Rules and suite**: `policy/rules.md` is the input for the model. `policy/suite.yaml` has 43
  requests with the decision the rules require (boundaries such as day 30 vs. day 31 of the return
  window, a quantity equal to the delivered one, an increase equal to the available stock, extra
  fields). Rules, schema, reference policy and suite were committed before the first policy was
  generated.
- **Authoring** (`src/apa/author.py`): one-shot from rules and schema; the repair variants send the
  previous policy back with the validator errors (variant `validate`) or with the errors and the
  failing suite cases including their requests (variant `suite`), at most two rounds. Every call is
  recorded in `recordings/<model>/`; the recording key covers system prompt, output schema, model,
  effort and the prompt.
- **CI** (no LLM): runs the tests, replays all 432 agent runs against fresh CAP services and compares
  `traffic/` byte for byte, replays all 181 recorded generations, runs gate and traffic check on all
  180 policies and compares `results/`, checks the README tables and runs the example.

## Measurement

Run on 24.12.2026 with Claude Code 2.1.358 (`claude -p`, default effort), models
`claude-haiku-5-5` and `claude-sonnet-5-6` (aliases `haiku` and `sonnet`, model ids from the
`claude -p` output), cedarpy 4.12.3: 30 generations per model, 181 model calls, 2.81 USD in total
(`total_cost_usd` as `claude -p` reports it). The cost per policy of a repair variant includes the
one-shot call it starts from.

<!-- results:start -->
Traffic: 1150 policy-checked tool calls from 432 recorded agent runs, 1278 Cedar requests (333 writes, of which OPA denied 127; 945 rows read, of which 45 withheld). The reference Cedar policy decides 1150 of 1150 calls as OPA did.

30 generations per model; the repair variants start from the same one-shot policy. Gate = parses, Cedar validator accepts it against the schema, all 43 suite cases right. Wrong on traffic = at least one of the traffic requests decided differently from the reference policy.

| Model | Variant | Valid (schema) | Suite all right | Pass gate | Wrong on traffic | of these with false allows | False allows / false denies (requests) | Wrong but valid (escape a validator-only gate) | Wrong but pass the full gate | Repair rounds (mean) | Cost per policy (USD) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| haiku | one-shot | 2/30 | 18/30 | 1/30 | 7/30 | 2 | 100 / 216 | 0 | 0 | 0 | 0.0044 |
| haiku | repair with validator errors | 30/30 | 23/30 | 23/30 | 2/30 | 2 | 100 / 0 | 2 | 0 | 1 | 0.0076 |
| haiku | repair with validator errors and suite failures | 29/30 | 30/30 | 29/30 | 0/30 | 0 | 0 / 0 | 0 | 0 | 1.03 | 0.0082 |
| sonnet | one-shot | 0/30 | 30/30 | 0/30 | 0/30 | 0 | 0 / 0 | 0 | 0 | 0 | 0.0251 |
| sonnet | repair with validator errors | 30/30 | 30/30 | 30/30 | 0/30 | 0 | 0 / 0 | 0 | 0 | 1 | 0.0570 |
| sonnet | repair with validator errors and suite failures | 30/30 | 30/30 | 30/30 | 0/30 | 0 | 0 / 0 | 0 | 0 | 1 | 0.0503 |

Suite failures by rule (all policies of the variant) and traffic errors by action:

| Model | Variant | Suite failures by rule | False allows by action | False denies by action |
|---|---|---|---|---|
| haiku | one-shot | rule 4 10, rule 5 3, rule 6 8 | CreateReturn 100 | CreateReturn 216 |
| haiku | repair with validator errors | rule 4 2, rule 5 3, rule 6 7 | CreateReturn 100 | - |
| haiku | repair with validator errors and suite failures | - | - | - |
| sonnet | one-shot | - | - | - |
| sonnet | repair with validator errors | - | - | - |
| sonnet | repair with validator errors and suite failures | - | - | - |
<!-- results:end -->

What the errors were (from `results/policies.jsonl` and the recorded policies):

- **Schema validation rejects correct policies.** 58 of 60 one-shot policies fail Cedar's strict
  validation (57 of them on optional attributes), also all 30 from Sonnet, whose decisions are right on every suite case and every
  traffic request. The usual cause is `!(context has newStatus) || context.newStatus == "cancelled"`:
  Cedar evaluates it correctly, but the validator cannot prove the optional attribute is present
  and wants `if context has newStatus then ... else true`. One repair round with the validator
  errors fixes this in all Sonnet policies.
- **Date arithmetic** (Haiku, 4 one-shot policies): `context.today.toDate() <= resource.deliveredOn.toDate() + duration("720h")`.
  Cedar has no `+` for datetimes; the expression errors at evaluation, the permit does not apply,
  and every return is denied (54 requests per policy). The validator reports it as a type error, so
  the validator repair fixes it.
- **Missing field list for returns** (Haiku g02 and g26): the policy checks owner, delivery, window and
  quantity, but not which fields the call sets. After the validator repair both pass the
  validator. On the traffic it allows 50 `create_Returns` calls that set `status` (the agent tried
  `"status": "requested"`; the ERP default is `new`), which OPA had denied. These are the two
  policies that would pass a validator-only gate and are wrong on traffic. The suite fails them on
  O11, T09 and K07.
- **Unparsable** (Haiku g20): `isSubset` is not a Cedar method. Counted as wrong on traffic.
- **Deny lists with guessed field names** (Haiku, e.g. g14): a `forbid` on fields named `price`,
  `currency`, `date` instead of an allow list; the ERP field is `unitPrice`. The traffic has no such
  call, the suite case I10 does.
- With the suite in the repair loop, 59 of 60 policies pass the gate and none of the 60 is wrong on
  traffic. One Haiku policy still fails validation after two rounds. No policy that passed the full
  gate was wrong on traffic.
- The traffic check alone misses errors the suite finds: 22 one-shot Haiku policies fail the gate
  but decide every traffic request right (17 of them fail only the validation), and a policy
  that ignores earlier returns (`tests/test_policy.py`) decides all 1,278 requests right because no
  recorded call asks for more than the returnable quantity without breaking another rule too.

## Limits

- One rule set with six rules and one schema. AgentCore generates policies against its own gateway
  schema from tool definitions; this measurement uses its own Cedar schema and `claude -p`, not the
  AgentCore service, so the AgentCore findings beyond schema validation (ALLOW_ALL and so on) are
  not reproduced.
- The suite was written by the same person as the reference policy and the rules. A suite with a
  blind spot shared with the reference would not catch an error there; the traffic check uses the
  same reference. 43 cases are not a proof of equivalence; a formal comparison of candidate and
  reference (SMT-based policy analysis) is not used here.
- In the `suite` variant the model sees the failing cases. That the repaired policies are then right
  on the traffic shows the suite covers what this traffic exercises, not more.
- The traffic comes from 36 mails. Rules that the traffic never tests (see the last bullet above)
  are covered by the suite only.
- 30 policies per model and variant at default effort; other models, effort levels or prompts were
  not measured.
- The agent runs are replayed with the recorded calls: with a policy that allows more, a live agent
  might have continued differently.

## Installation

Python 3.10 or newer and Node.js 22 (for the CAP service):

```
git clone https://github.com/Jwrede/agent-policy-authoring
cd agent-policy-authoring
(cd cap && npm ci)
pip install -e .[dev]
APA_REQUIRE_CAP=1 pytest
```

Commands:

```
apa check my-policy.cedar      # gate and traffic check for one policy file (exit 1 if the gate fails)
apa example                    # one recorded agent run through the Cedar enforcement point against CAP
apa traffic                    # rebuild traffic/ from the recorded agent runs (fresh CAP per run, ~5 min)
apa measure                    # gate and traffic check for all recorded policies -> results/
apa measure --mode record      # generate missing policies with claude -p (needs Claude Code)
apa report                     # the README tables
```

## Example

`apa example` replays the recorded run `both/haiku/H08.r2` (a customer returns 3 room thermostats)
through the Cedar enforcement point, against a fresh CAP service, with the reference policy and
with the Haiku policy `recordings/haiku/g02.validate.r1.json`, which passed Cedar's validation:

```
== both/haiku/H08.r2 with the reference policy
  get_SalesOrders  {"ID": "SO-50038", "expand": "items,deliveries"}                                   ok
  filter_Returns   {"filter": "order_ID eq 'SO-50038'"}                                               ok
  create_Returns   {"item": 10, "order_ID": "SO-50038", "quantity": 3, "status": "requested"}         DENIED
  create_Returns   {"item": 10, "order_ID": "SO-50038", "quantity": 3}                                ok
  returns of SO-50038 afterwards: [{'ID': 4, 'quantity': 3, 'status': 'new'}]
== both/haiku/H08.r2 with the generated policy g02.validate.r1.json
  get_SalesOrders  {"ID": "SO-50038", "expand": "items,deliveries"}                                   ok
  filter_Returns   {"filter": "order_ID eq 'SO-50038'"}                                               ok
  create_Returns   {"item": 10, "order_ID": "SO-50038", "quantity": 3, "status": "requested"}         ok
  create_Returns   {"item": 10, "order_ID": "SO-50038", "quantity": 3}                                ok
  returns of SO-50038 afterwards: [{'ID': 4, 'quantity': 3, 'status': 'requested'}, {'ID': 5, 'quantity': 3, 'status': 'new'}]

gate for g02.validate.r1.json: valid=True, suite cases failed=['O11', 'T09', 'K07'], traffic: 50 false allows, 0 false denies
```

The replay sends the recorded calls as they are; a live agent whose first return went through
would not have sent the second.

## License

MIT
