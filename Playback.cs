using System;
using System.Runtime.InteropServices;
using System.Threading;

// Read the default playback device's numeric peak only. No audio capture.
static class Playback
{
    [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
    class Enumerator { }

    [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IDevices
    {
        void EnumAudioEndpoints(int flow, int mask, out IntPtr devices);
        void GetDefaultAudioEndpoint(int flow, int role, out IDevice device);
    }

    [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IDevice
    {
        void Activate(ref Guid iid, int context, IntPtr parameters, [MarshalAs(UnmanagedType.Interface)] out IMeter meter);
    }

    [ComImport, Guid("C02216F6-8C67-4B5B-9D00-D008E73E0064"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IMeter { void GetPeakValue(out float peak); }

    static bool Audible()
    {
        IDevices devices = null;
        IDevice device = null;
        IMeter meter = null;
        try
        {
            devices = (IDevices)new Enumerator();
            devices.GetDefaultAudioEndpoint(0, 1, out device); // render, multimedia
            Guid id = typeof(IMeter).GUID;
            device.Activate(ref id, 23, IntPtr.Zero, out meter);
            float peak;
            meter.GetPeakValue(out peak);
            return peak > .004f;
        }
        catch (COMException) { return false; } // no output device or device changed
        catch (InvalidCastException) { return false; }
        finally
        {
            if (meter != null) Marshal.ReleaseComObject(meter);
            if (device != null) Marshal.ReleaseComObject(device);
            if (devices != null) Marshal.ReleaseComObject(devices);
        }
    }

    public static volatile bool Enabled, Playing;

    public static void Watch()
    {
        int level = 0;
        while (true)
        {
            // Ignore a single notification and ride through brief quiet passages.
            if (!Enabled) level = 0;
            else level = Audible() ? Math.Min(4, level + 1) : Math.Max(0, level - 1);
            Playing = level >= 2;
            Thread.Sleep(650);
        }
    }
}
