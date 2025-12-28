/** @type {import('next').NextConfig} */
const nextConfig = {
  // Static export configuration for CDN deployment
  output: "export",

  // Image optimization disabled for static export
  images: {
    unoptimized: true,
  },

  // Better compatibility with static hosting
  trailingSlash: true,

  // Security headers
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          {
            key: "X-Frame-Options",
            value: "DENY",
          },
          {
            key: "X-Content-Type-Options",
            value: "nosniff",
          },
          {
            key: "Referrer-Policy",
            value: "origin-when-cross-origin",
          },
        ],
      },
    ];
  },
};

module.exports = nextConfig;
