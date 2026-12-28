// Build-time conversion of the supplied HCM-UTE logo. Uses only System.Drawing.
using System;
using System.IO;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;

public static class MakeIcon {
    static byte[] Frame(Bitmap logo, int size) {
        // Coordinates on the original 455 x 407 PNG. Keep the white field inside
        // the seal. At small sizes omit the wordmark instead of rasterizing tiny text.
        bool full = size >= 64;
        int width = full ? 421 : 328;
        using (var canvas = new Bitmap(width, width))
        using (var icon = new Bitmap(size, size))
        using (var stream = new MemoryStream()) {
            using (var g = Graphics.FromImage(canvas))
            using (var brush = new TextureBrush(logo, WrapMode.Clamp)) {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.TranslateTransform(width / 2f - 226, full ? 5 : 2);
                g.FillEllipse(brush, 65, 0, 322, 323);
                if (full) {
                    using (var badge = new GraphicsPath()) {
                        badge.AddArc(61,336,22,22,180,90);
                        badge.AddArc(370,336,22,22,270,90);
                        badge.AddArc(370,388,22,22,0,90);
                        badge.AddArc(61,388,22,22,90,90);
                        badge.CloseFigure();
                        g.FillPath(brush, badge);
                    }
                }
            }
            using (var g = Graphics.FromImage(icon)) {
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.PixelOffsetMode = PixelOffsetMode.Half;
                g.DrawImage(canvas, 0, 0, size, size);
            }
            icon.Save(stream, ImageFormat.Png);
            return stream.ToArray();
        }
    }

    public static void Build(string root) {
        int[] sizes = {16, 32, 48, 64, 128, 256};
        using (var logo = new Bitmap(Path.Combine(root, "assets/v2/branding/hcmute_logo.png")))
        using (var output = new MemoryStream())
        using (var writer = new BinaryWriter(output)) {
            if (logo.Width != 455 || logo.Height != 407)
                throw new InvalidDataException("Unexpected HCM-UTE logo dimensions");
            byte[][] frames = Array.ConvertAll(sizes, n => Frame(logo, n));
            writer.Write((short)0);
            writer.Write((short)1);
            writer.Write((short)sizes.Length);
            int offset = 6 + 16 * sizes.Length;
            for (int i = 0; i < sizes.Length; ++i) {
                byte side = (byte)(sizes[i] % 256);
                writer.Write(new byte[]{side, side, 0, 0});
                writer.Write((short)1);
                writer.Write((short)32);
                writer.Write(frames[i].Length);
                writer.Write(offset);
                offset += frames[i].Length;
            }
            foreach (var bytes in frames) writer.Write(bytes);
            File.WriteAllBytes(Path.Combine(root, "assets/icons/app_icon.ico"), output.ToArray());
        }
    }
}
