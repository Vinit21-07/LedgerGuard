/** @type {import('next').NextConfig} */
const backendApiUrl = process.env.BACKEND_API_URL?.replace(/\/$/, "");

const nextConfig = {
  devIndicators: false,
  async rewrites() {
    if (!backendApiUrl) {
      return [];
    }
    return [
      {
        source: "/api/:path*",
        destination: `${backendApiUrl}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
