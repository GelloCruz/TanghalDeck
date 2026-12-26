#version 440
layout(location = 0) in vec4 qt_Vertex;
layout(location = 1) in vec2 qt_MultiTexCoord0;
layout(location = 0) out vec2 uv;
layout(location = 1) out float mean;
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
out gl_PerVertex { vec4 gl_Position; };
void main() {
    uv = qt_MultiTexCoord0;
    gl_Position = qt_Matrix * qt_Vertex;
    // average brightness of the picture (contrast pivots around it): read only at the 4 corners
    mean = 0.5;
    if (abs(con - 1.0) > 0.001) {
        float total = 0.0;
        for (int y = 0; y < 8; y++)
            for (int x = 0; x < 8; x++)
                total += dot(textureLod(source, (vec2(x, y) + 0.5) / 8.0, 0.0).rgb, vec3(0.299, 0.587, 0.114));
        mean = total / 64.0;
    }
}
