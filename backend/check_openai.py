from openai import APIStatusError, OpenAI


def main() -> int:
    try:
        from config import settings

        with OpenAI(
            api_key=settings.openai_api_key.get_secret_value(),
            timeout=30.0,
            max_retries=0,
        ) as client:
            response = client.responses.create(
                model=settings.openai_model,
                input="Reply with exactly: OpenAI connection OK",
                reasoning={"effort": "none"},
                max_output_tokens=32,
                store=False,
            )
            text = response.output_text

        if not text:
            print("OpenAI connection failed: no response text.")
            return 1

        print(text)
        return 0
    except APIStatusError as error:
        print(f"OpenAI connection failed (HTTP {error.status_code}).")
    except Exception:
        print("OpenAI connection failed. Check configuration and network access.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
