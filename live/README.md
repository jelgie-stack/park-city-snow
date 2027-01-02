# Live drive times and airport status

`worker.js` is a small Cloudflare Worker. It reads UDOT’s road signs and the FAA’s airport status every 5 minutes and gives the home page one short answer. Until it is running, the home page hides the live strip.

## Set it up (once)

1. **Get a UDOT key.** Sign up at https://udottraffic.utah.gov/developers/doc, log in, and request a developer key on the same page. It’s free.
2. **Create the Worker.** In Cloudflare, open **Workers & Pages**, create a Worker, and name it `live`. Deploy the sample, choose **Edit code**, replace everything with `worker.js`, and deploy again.
3. **Add the key.** In the Worker’s **Settings**, under **Variables and Secrets**, add a **Secret** named `UDOT_KEY`. Never put the key in this repository.
4. **Give it an address.** In **Settings**, under **Domains & Routes**, add the custom domain `live.parkcitypow.com`.
5. **Check it.** Open https://live.parkcitypow.com/. `drive` and `airport` should both have values.

Changes to `worker.js` here don’t reach Cloudflare by themselves. Paste the new version in and deploy.

## Limits

- The drive into town starts at the mouth of Parleys Canyon, where the sign is, not at the airport. The drive out starts at Jeremy Ranch.
- The FAA reports airport-wide delays. One flight can be late when it says “No FAA delays”.
- UDOT’s signs sometimes show a warning in place of a time. The page then leaves that number out.
