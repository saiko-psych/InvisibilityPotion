using System.IO;
using System.Reflection;
using Jotunn.Managers;

namespace InvisibilityPotion.Items
{
    public static class Localization
    {
        /// <summary>Items/&lt;language&gt;.json, named like Valheim's own languages. A language that is missing here shows the English texts.</summary>
        private static readonly string[] Languages = { "English", "German" };

        public static void Register()
        {
            var loc = LocalizationManager.Instance.GetLocalization();
            foreach (var language in Languages)
                using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream($"InvisibilityPotion.Items.{language}.json"))
                using (var reader = new StreamReader(stream))
                    loc.AddJsonFile(language, reader.ReadToEnd());
        }
    }
}
