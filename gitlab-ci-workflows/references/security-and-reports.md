# Security scanning templates and report artifacts

Load when enabling GitLab's built-in scanners (SAST, secret detection, dependency, container, IaC) or publishing test, coverage and scan reports to the merge request UI.

## Report artifacts

Special artifact types integrate with GitLab UI:

```yaml
artifacts:
  when: always
  paths: [reports/]
  reports:
    junit: reports/junit.xml
    codequality: reports/gl-code-quality.json
    sast: reports/gl-sast.json
    dependency_scanning: reports/gl-dependency-scanning.json
    container_scanning: reports/gl-container-scanning.json
    coverage_report:
      coverage_format: cobertura
      path: reports/coverage.xml
```

GitLab MR UI highlights regressions automatically when the reports are uploaded.

## Security scanning: built-ins

GitLab ships templates for SAST, DAST, dependency scanning, container scanning, secret detection, and IaC scanning. Availability by tier and the current include syntax change between releases: check [GitLab's application security docs](https://docs.gitlab.com/user/application_security/) for your version.

```yaml
include:
  - template: Security/SAST.gitlab-ci.yml
  - template: Security/Secret-Detection.gitlab-ci.yml
  - template: Jobs/Dependency-Scanning.v2.gitlab-ci.yml   # SBOM-based analyzer; replaces the legacy Security/Dependency-Scanning template
  - template: Security/Container-Scanning.gitlab-ci.yml
  - template: Security/IaC-Scanning.gitlab-ci.yml
```

The Gemnasium-based `Security/Dependency-Scanning.gitlab-ci.yml` pipeline analyzer is deprecated (GitLab 17.9; proposed removal in 20.0). Use the SBOM-based scan for new pipelines and follow GitLab's migration guide for existing ones.

Customize via variables:

```yaml
variables:
  SAST_EXCLUDED_PATHS: "spec, test, tests, tmp, node_modules"
  SECRET_DETECTION_EXCLUDED_PATHS: "fixtures, testdata"
  CS_IMAGE: $CI_REGISTRY_IMAGE:$CI_COMMIT_SHORT_SHA
```

Complement with [`container-image-hardening`](../../container-image-hardening) and [`security-hardening`](../../security-hardening).
