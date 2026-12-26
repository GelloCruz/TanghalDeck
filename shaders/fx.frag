#version 440
layout(location = 0) in vec2 uv;
layout(location = 1) in float mean;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float bri;
    float con;
    float sat;
    float sigma;
    float stepPx;
    vec2 dir;
};
layout(binding = 1) uniform sampler2D source;
void main() {
    vec3 c = texture(source, uv).rgb;
    if (sigma > 0.01) {                 // one direction of a Gaussian blur
        float total = 1.0;
        for (int i = 1; i <= 12; i++) {
            float d = float(i) * stepPx;
            float k = exp(-0.5 * d * d / (sigma * sigma));
            c += k * (texture(source, uv + dir * d).rgb + texture(source, uv - dir * d).rgb);
            total += 2.0 * k;
        }
        c /= total;
    }
    float light = dot(c, vec3(0.299, 0.587, 0.114));
    c = (vec3(light) + (c - vec3(light)) * sat) * (bri * con) + vec3(mean * bri * (1.0 - con));
    fragColor = vec4(clamp(c, 0.0, 1.0), 1.0) * qt_Opacity;
}
