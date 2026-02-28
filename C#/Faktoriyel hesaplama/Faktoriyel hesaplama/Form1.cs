namespace Faktoriyel_hesaplama
{
    public partial class Form1 : Form
    {
        int i;
        int sonuc = 1;

        public Form1()
        {
            InitializeComponent();
        }

        private void btn1_Click(object sender, EventArgs e)
        {
            int i;
            int sonuc = 1;

            for (i = 1; i <= Convert.ToInt32(tb1.Text); i++)
            {
                sonuc = sonuc * i;
            }

            lbl1.Text = sonuc.ToString();
        }

        
    }
}
