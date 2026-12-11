// Fallback text when an API call fails without a readable `detail`. Behind the Next proxy a stopped API shows up
// as a bare 500, the same as an unhandled error inside the API, so the message names both.
export const apiFailure = (status: number) =>
  status === 500 ? "The finlab API failed or isn't running. Is it running on port 8010?" : `The API answered ${status}.`;
