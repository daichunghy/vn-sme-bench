# Publish to GitHub

Create the dedicated repository `daichunghy/vn-sme-bench` with your intended
visibility. For publication by a branch and pull request, initialize the
repository with a README so the default branch has a starting commit. The
source archive contains the project's own README, license, tests and CI.

If you are pushing the initial commit directly with Git, create an empty
repository and extract the 0.3.1 source archive. Commit the contents of its
`vn-sme-bench-0.3.1` directory as the repository root and push the initial
branch.

After upload, verify the commit contents and check the Actions runs for
Python 3.11, 3.12 and 3.13. The integration test uses the offline reference
agent. Model comparison results require independent model runs and matching
manifests.
