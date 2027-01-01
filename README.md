# Nova AI

A bilingual Alexa custom skill for Echo Show 5 (3rd generation). It uses AWS Lambda and the OpenAI Responses API, with no external Python dependencies.

## Use

- English: **Alexa, open Nova Assistant**. Then say **ask [your question]**.
- German: **Alexa, öffne Nova Assistent**. Then say **frage [deine Frage]**.
- Say **start a new conversation** or **neues Gespräch** to clear session history. Stop ends the skill.

## AWS setup

1. Create a Python 3.13 Lambda function called `nova-ai-alexa` in `eu-west-1` (Ireland), with basic CloudWatch logging only. Use `lambda_function.lambda_handler` as the handler. Keep public Function URLs disabled. Set the timeout to 8 seconds.
2. Deploy `lambda_function.py` at the root of the function deployment package.
3. Set `ALEXA_SKILL_ID` to your own skill ID and `OPENAI_API_KEY` to your project's API key in the Lambda environment variables, using the AWS console. Optionally set `OPENAI_MODEL` (default: `gpt-6-luna`). Do not put secret values in Git or chat.
4. Add an Alexa Skills Kit trigger restricted to your exact skill ID. In the Alexa Developer Console, set the AWS Lambda ARN as the skill endpoint, save, and enable Development testing.
5. Build the English (UK) and German (DE) interaction models. The custom intents are `AskIntent`, with `question` of type `AMAZON.SearchQuery`, and `ClearConversationIntent`.

## Local development

Use Python 3.13. No dependency installation is required. The local `.env` is ignored; the deployed Lambda reads the environment variables configured in AWS. Never commit real keys. To test the live API locally, export the environment variables privately before running your test.

For deployment from a Mac, install the [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) and sign in with temporary console credentials. Select the same AWS account that owns `nova-ai-alexa`.

```bash
aws login --profile nova --region eu-west-1
python3 deploy_nova.py --profile nova
python3 deploy_nova.py --profile nova --deploy
```

The first script command compares the local package to the deployed package. `--deploy` updates the code of the existing function and verifies the result. Add `--configure-key` when you need to set or rotate `OPENAI_API_KEY` from the local `.env`. The script gives the AWS CLI a temporary file readable only by your user, removes the file when the command finishes, and preserves the function's other environment variables. AWS Lambda encrypts environment variables at rest.

## Privacy and limitations

Nova sends recognized questions and a short rolling session history to OpenAI. It requests `store: false` and does not save conversations in a database. Alexa's own service still processes voice input. The assistant does not replace Alexa or run continuously in the background. API usage and AWS usage may incur charges. Set budgets and monitor usage. Custom touchscreen visuals can be added later with Alexa Presentation Language (APL).
