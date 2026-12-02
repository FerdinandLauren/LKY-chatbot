const nextConfig = {
  reactStrictMode: true,
  async rewrites() {
    // Proxy API calls in development so the browser never needs CORS.
    const target = process.env.BACKEND_URL || "http://127.0.0.1:8000";
    return [{ source: "/api/:path*", destination: `${target}/api/:path*` }];
  },
};

module.exports = nextConfig;
