import { createServer } from "./http/app.ts";

const port = Number(process.env.PORT ?? 4311);
const host = process.env.HOST ?? "127.0.0.1";
const server = createServer();
server.listen(port, host, () => console.log(`AI 新闻 PPT Studio: http://${host}:${port}`));
