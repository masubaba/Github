namespace Tek_çift_sayı_bulma
{
    public partial class Form1 : Form
    {
        public Form1()
        {
            InitializeComponent();
        }

        private void btn1_Click(object sender, EventArgs e)
        {
            int sayi1;
            sayi1 = Convert.ToInt32(tb1.Text);

            if (sayi1 % 2 == 0)
            {
                lbl1.Text = "Bu sayı çifttir.";
            }
            else
            {
                lbl1.Text = "Bu sayı tektir.";
            }
        }
    }
}
