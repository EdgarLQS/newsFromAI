import { createApp } from "./http/app.ts";
import { JobService } from "./jobs/service.ts";

const host = process.env.HOST ?? "127.0.0.1";
const port = Number(process.env.PORT ?? "4312");

if (!Number.isInteger(port) || port <= 0 || port > 65535) {
  throw new Error(`PORT 无效：${process.env.PORT}`);
}

const server = createApp({ jobService: new JobService() });
server.listen(port, host, () => {
  console.log(`PPT 转视频服务已启动：http://${host}:${port}`);
});
