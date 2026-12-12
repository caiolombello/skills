---
name: terraform-iac-expert
description: Use when changing Terraform/OpenTofu code or AWS infrastructure through IaC. Covers module design, state, validation, PR plans and the apply workflow. Not for read-only AWS inventory (use awscli-workflows).
---
# Terraform IaC Expert

Provides specialist guidance on Terraform Infrastructure as Code, covering module design, project structure, state management, testing, governance and security.

## Workflow policy (AWS changes and deployments)

This is the single statement of the Terraform-first policy. Other skills link here instead of restating it. Organizations with a different pipeline can replace this section; the rest of the skill does not depend on it.

- Declare AWS infrastructure changes and deployments in Terraform for every environment, including sandboxes, homologation and production. Open a PR and review the speculative plan for the exact revision in each affected workspace.
- Apply only through the authorized pipeline (for example HCP Terraform, formerly Terraform Cloud, or the organization's equivalent). A merge, green CI or a successful plan alone does not authorize apply. Use [awscli-workflows](../awscli-workflows/SKILL.md) for inventory, diagnosis and verification. Avoid direct changes through the AWS CLI, console, SDKs or provisioners.
- Live-incident exception: when an authorized incident commander needs containment faster than the pipeline allows, a scoped direct change is allowed. Record who changed what and why, keep it minimal and reversible, and reconcile it into Terraform (PR, plan showing no unexpected drift) once the incident is stable. Never use this path for routine work or to skip review.
- Check the owning stack and state for existing resources before changing them. Use supported import or refactoring mechanisms when adopting or moving resources. When the provider cannot express a desired change, document the gap and check supported declarative options before proposing any separately authorized workflow.
- HCP Terraform runs Terraform, not OpenTofu. For OpenTofu, use the pipeline that your organization has approved for it; module, state and validation guidance below applies to both.

## Parameterize module inputs and rule groups

- Expose supported dimensions that can vary by environment, account, Region, workload or policy. Prefer explicit typed inputs, secure defaults and validations. Keep module invariants in code and environment values in the calling stack.
- Model independently managed rule groups as a typed map with stable keys and group-specific settings. Expose per-rule options where they vary independently. Keep required controls enforced and preserve the provider's ordering semantics.
- Review plans with default inputs and with a single group changed. Confirm unrelated groups, priorities and resource addresses stay stable. See [granular rule-group configuration](references/best-practices.md#granular-configuration-per-rule-group).

## How to use this skill

Read `references/best-practices.md` for project structure, module design, state, testing, governance and anti-patterns. For a module design request, provide variables (types and validations), outputs, file layout, a usage example in a live stack, and naming and tags.

## When NOT to use this skill

- Questions about other IaC tools (CloudFormation, Pulumi, etc.) — unless the user wants a comparison.
- Read-only cloud-resource questions that require no Terraform context.
- Debugging problems unrelated to architecture or best practices.

## References

- `references/best-practices.md` — local knowledge base with full structure, module design, state, testing, security, and anti-patterns.
- HashiCorp Terraform docs: https://developer.hashicorp.com/terraform
- Terraform Registry: https://registry.terraform.io
- Gruntwork style guide: https://docs.gruntwork.io/guides/style/terraform-style-guide
