// Render the project's static/mark.svg geometry at Windows icon sizes.
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;

class IconBuilder {
    static byte[] Draw(int size) {
        using(var img=new Bitmap(size,size,PixelFormat.Format32bppArgb))
        using(var g=Graphics.FromImage(img))
        using(var path=new GraphicsPath())
        using(var bg=new SolidBrush(Color.FromArgb(105,229,191)))
        using(var pen=new Pen(Color.FromArgb(13,36,34),size<=24?3.9f:3.2f))
        using(var stream=new MemoryStream()) {
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.PixelOffsetMode=PixelOffsetMode.Half;
            g.ScaleTransform(size/40f,size/40f);
            path.AddArc(0,0,22,22,180,90);
            path.AddArc(18,0,22,22,270,90);
            path.AddArc(18,18,22,22,0,90);
            path.AddArc(0,18,22,22,90,90);
            path.CloseFigure();
            g.FillPath(bg,path);
            pen.StartCap=pen.EndCap=LineCap.Round;
            pen.LineJoin=LineJoin.Round;
            g.DrawLines(pen,new[]{new Point(8,27),new Point(17,16),new Point(23,22),new Point(32,10)});
            g.DrawLines(pen,new[]{new Point(22,10),new Point(32,10),new Point(32,20)});
            g.DrawLine(pen,8,32,32,32);
            img.Save(stream,ImageFormat.Png);
            return stream.ToArray();
        }
    }
    static void Main(string[] args) {
        int[] sizes={16,20,24,32,40,48,64,96,128,256};
        byte[][] frames=Array.ConvertAll(sizes,Draw);
        using(var wr=new BinaryWriter(File.Create(args[0]))) {
            wr.Write(new byte[]{0,0,1,0,(byte)sizes.Length,0});
            int pos=6+16*frames.Length;
            for(int i=0;i<sizes.Length;i++) {
                byte n=(byte)sizes[i];
                wr.Write(new byte[]{n,n,0,0,1,0,32,0});
                wr.Write(frames[i].Length);
                wr.Write(pos);
                pos+=frames[i].Length;
            }
            foreach(byte[] frame in frames) wr.Write(frame);
        }
    }
}
