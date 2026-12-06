# Azure deployment (sketch, not verified)

`main.bicep` declares the managed identity, an Azure OpenAI account, PostgreSQL Flexible Server 16 and a Container Apps environment. It is a design sketch only. It has not been deployed, and `az bicep build` has not been run.

Before use: move the database password to Key Vault, add the Container Apps for `apiImage` and `uiImage`, grant the identity the Cognitive Services OpenAI user role, and set `MODEL_PROVIDER=azure` with `AZURE_OPENAI_ENDPOINT` and `AZURE_OPENAI_DEPLOYMENT`. Live Azure was not reachable for this project, so the Azure path is unverified.

Build the API image from the project root with
`docker build -f backend/Dockerfile --target runtime -t p23-api .`.
The test stage additionally copies `deploy/init.sql` to verify it matches the
canonical backend schema; the runtime image does not include the test suite.
