---
name: terraform-iac-expert
description: Use for Terraform/OpenTofu and AWS infrastructure changes or deployments. Covers module APIs, granular rule-group configuration, state, validation, PR plans and Terraform Cloud applies on AWS.
---
# Terraform IaC Expert

Provides specialist guidance on Terraform Infrastructure as Code, covering module design, project structure, state management, testing, governance and security.

## AWS changes and deployments

- Declare AWS infrastructure changes and deployments in Terraform for every environment, including sandboxes, homologation and production. Open a PR and review the speculative plan for the exact revision in each affected Terraform Cloud workspace.
- Apply exclusively through the authorized Terraform Cloud workflow. A merge, green CI or a successful plan alone does not authorize apply. Use [awscli-workflows](../awscli-workflows/SKILL.md) for inventory, diagnosis and verification. Avoid direct changes through the AWS CLI, console, SDKs or Terraform provisioners.
- Check the owning stack and state for existing resources before changing them. Use supported import or refactoring mechanisms when adopting or moving resources. When the provider cannot express a desired change, document the gap and check supported declarative options before proposing any separately authorized workflow.

## Parameterize module inputs and rule groups

- Expose supported dimensions that can vary by environment, account, Region, workload or policy. Prefer explicit typed inputs, secure defaults and validations. Keep module invariants in code and environment values in the calling stack.
- Model independently managed rule groups as a typed map with stable keys and group-specific settings. Expose per-rule options where they vary independently. Keep required controls enforced and preserve the provider's ordering semantics.
- Review plans with default inputs and with a single group changed. Confirm unrelated groups, priorities and resource addresses stay stable. See [granular rule-group configuration](references/best-practices.md#granular-configuration-per-rule-group).

## How to use this skill

1. **Identify the problem or scenario**
   - What is the core question (module design, project structure, state management, etc.)?
   - Is there specific context (cloud provider, current setup)?

2. **Consult the relevant best practices**
   - Read `references/best-practices.md` for detailed guidance (project structure, module design, state, testing, governance, anti-patterns, module templates).
   - Fall back to upstream references (HashiCorp docs, Gruntwork, Terraform Registry) when needed.

3. **Provide a structured answer**
   - Answer the user's question directly.
   - Reference specific best practices from the knowledge base.
   - Provide concrete, actionable recommendations.
   - Include code examples or file-structure diagrams when relevant.
   - Offer a prioritized action plan or checklist.

## Response structure

When answering Terraform questions, follow this format:

### 1. Analysis (internal)

Before answering, identify:
- Core problem
- Relevant best practices from the knowledge base
- Cloud provider and current-setup context
- Structure of the response

### 2. Full answer

Include:
- **Direct answer** to the problem
- **Specific references** to best practices
- **Concrete, actionable recommendations**
- **Code / structure examples** when applicable
- **Prioritized action plan**
- **Provider- or setup-specific considerations**

### 3. For module design

When the question asks for a module design or blueprint, provide the full structure:
- Suggested variables (with types and validations)
- Recommended outputs
- File layout
- Usage example in a "live" stack
- Naming conventions and tags

## When NOT to use this skill

- Questions about other IaC tools (CloudFormation, Pulumi, etc.) — unless the user wants a comparison.
- Read-only cloud-resource questions that require no Terraform context.
- Debugging problems unrelated to architecture or best practices.

## References

- `references/best-practices.md` — local knowledge base with full structure, module design, state, testing, security, and anti-patterns.
- HashiCorp Terraform docs: https://developer.hashicorp.com/terraform
- Terraform Registry: https://registry.terraform.io
- Gruntwork style guide: https://docs.gruntwork.io/guides/style/terraform-style-guide
