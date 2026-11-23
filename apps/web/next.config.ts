import type { NextConfig } from "next";

// 브라우저는 /api/...만 부르고 Next가 API 서버로 넘긴다. 서버가 주는 상대 주소(job.url, 스냅샷 파일)를 그대로 쓰고 CORS도 필요 없다.
const API_ORIGIN = process.env.API_ORIGIN ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_ORIGIN}/api/:path*` }];
  },
};

export default nextConfig;
